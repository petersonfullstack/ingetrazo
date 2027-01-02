# SPDX-License-Identifier: GPL-3.0-or-later
"""The bars of the slabs of a storey: a mesh at the bottom of each panel, by
itself or with more bars where it is not enough; bars on top over what holds
them, over columns without beams and where a cantilever is held; what goes
round openings and free edges; and the bars of joists. Each proposal is held
against the forces by :mod:`core.calc_slabs`."""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from functools import lru_cache

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from core import calc_slabs as slabs
from core import nbr6118 as code
from core import slab_strength
from core.calc_criteria import SUGGESTED
from core.calc_beam_bars import HOUR_KG, HOURS, MARK_KG, STEEL
from core.calc_slabs import Field, Floor, Mat, Rings, Verdict
from core.i18n import tr
from core.units import localized

#: The distances between bars the work measures, m.
APART = (.07, .08, .09, .10, .11, .12, .125, .14, .15, .16, .17, .18, .20)
#: What holds the bars of the top in place: their size and distance.
HOLD = ("CA-60", .005, .25)
#: The bars of the rib that closes a floor of joists.
RIM = ("CA-50", .008)
#: How much less a mesh with more bars here and there has to cost.
WORTH = .92


@dataclass
class Sheet:
    """Equal bars in a part of a floor."""

    face: str                             # ``low`` or ``high``
    steel: str
    d: float
    apart: float
    #: Which way they run, degrees, and the outline they fill.
    turn: float
    region: Polygon
    #: Depth of the middle of the bars from their face.
    deep: float
    host: int
    #: ``mesh``, ``more``, ``support``, ``edge``, ``hold``, ``column``,
    #: ``keep``, ``joist`` or ``flange``.
    use: str
    #: The leg at their two ends, m, into the slab; at the far one — where
    #: they run to — when it is another.
    leg: float = 0.0
    panel: str = ""
    #: The bars one by one, when they do not fill an outline.
    lines: np.ndarray | None = None
    leg_far: float | None = None

    @property
    def legs(self) -> tuple:
        return self.leg, self.leg if self.leg_far is None else self.leg_far

    @property
    def ways(self) -> tuple:
        """Along the bars and across them, in plan."""
        a = math.radians(self.turn)
        way = np.array((math.cos(a), math.sin(a)))
        return way, np.array((-way[1], way[0]))

    def spans(self) -> tuple:
        """From where to where it goes, along its bars and across them."""
        at = np.array(self.region.exterior.coords)[:, :2]
        return tuple((float(u.min()), float(u.max())) for u in (
            at @ w for w in self.ways))

    def bars(self) -> np.ndarray:
        """The two ends of each bar, as the engine lays them."""
        if self.lines is not None:
            return self.lines
        return _laid(self.region, self.turn, self.apart)

    @property
    def long(self) -> float:
        """Metres of bar."""
        ends = self.bars()
        return float(np.hypot(*(ends[:, 1] - ends[:, 0]).T).sum()) + len(
            ends) * sum(self.legs)

    @property
    def kg(self) -> float:
        return self.long * code.area(self.d) * STEEL

    @property
    def area(self) -> float:
        return code.area(self.d) / self.apart


@dataclass
class Drawn:
    """Bars drawn point by point: round openings and free edges, against
    punching."""

    steel: str
    d: float
    lines: list
    host: int
    use: str
    apart: float = 0.0

    @property
    def kg(self) -> float:
        return sum(float(np.linalg.norm(np.diff(np.asarray(v), axis=0),
                                        axis=1).sum())
                   for v in self.lines) * code.area(self.d) * STEEL


@dataclass
class Design:
    sheets: list
    drawn: list = field(default_factory=list)
    rings: dict = field(default_factory=dict)
    verdict: Verdict | None = None
    left: list = field(default_factory=list)

    @property
    def kg(self) -> float:
        return sum(s.kg for s in (*self.sheets, *self.drawn))

    @property
    def hours(self) -> float:
        return sum(s.kg * HOURS.get(round(s.d, 4), .1)
                   for s in (*self.sheets, *self.drawn))

    @property
    def marks(self) -> int:
        return len({(s.steel, s.d, s.apart, round(s.long / max(len(
            s.bars()), 1), 1)) for s in self.sheets})

    def cost(self, prices: dict | None = None) -> float:
        p = prices or {}
        steel = p.get("steel") or 1.0
        hour = p.get("labour") if p.get("steel") else None
        return (self.kg + MARK_KG * self.marks) * steel + self.hours * (
            hour or HOUR_KG * steel)


@lru_cache(maxsize=4096)
def _laid(region, turn: float, apart: float) -> np.ndarray:
    a = math.radians(turn)
    way = np.array((math.cos(a), math.sin(a)))
    across = np.array((-way[1], way[0]))
    x0, y0, x1, y1 = region.bounds
    c = np.array(((x0 + x1) / 2, (y0 + y1) / 2))
    off = (np.array(region.exterior.coords) - c) @ across
    low, high = off.min(), off.max()
    n = max(math.ceil((high - low) / apart - 1e-6), 1)
    p = c + across * ((low + high) / 2 + (np.arange(n) - (n - 1) / 2)
                      * apart)[:, None]
    cut = shapely.get_parts(shapely.intersection(shapely.linestrings(
        np.stack((p - way * 1e3, p + way * 1e3), 1)), region))
    cut = cut[shapely.length(cut) > .05]
    out = np.stack([shapely.get_coordinates(shapely.get_point(cut, k))
                    for k in (0, -1)], 1) if len(cut) else np.zeros((0, 2, 2))
    out.flags.writeable = False           # many have the same one
    return out


def mats(floor: Floor, sheets, drawn=()) -> list[Mat]:
    """The bars as :mod:`core.calc_slabs` reads them; of those ``drawn``, the
    bars in U that close the edges."""
    out = []
    for s in drawn:
        if s.use != "edge":
            continue
        lines = np.array(s.lines)         # in, out, up, in
        for top, (a, b) in ((False, (1, 0)), (True, (2, 3))):
            ways: dict = {}
            for line in lines:
                p, q = line[a][:2], line[b][:2]
                turn = round(math.degrees(math.atan2(*(q - p)[::-1])))
                ways.setdefault(turn, []).append((p, q))
            out += [Mat(top, s.d, s.steel, s.apart, np.array(some),
                        float(lines[0][a][2]), (9.0, 0.0), s.host)
                    for some in ways.values()]
    for s in sheets:
        lines = s.bars()
        if not len(lines):
            continue
        low, high = floor.z[s.host]
        out.append(Mat(s.face == "high", s.d, s.steel, s.apart, lines,
                       high - s.deep if s.face == "high" else low + s.deep,
                       s.legs, s.host))
    return out


def judge(floor: Floor, d: Design) -> Verdict:
    d.verdict = slabs.verify(floor, mats(floor, d.sheets, d.drawn), d.rings)
    return d.verdict


# ---- one direction of a panel ---------------------------------------------------------------

def _need(f: Field, turn: float, top: bool, d: float) -> np.ndarray:
    """The steel each point asks for along ``turn``, m² a metre of CA-50,
    with what the twist adds."""
    a = math.radians(turn)
    c, s = math.cos(a), math.sin(a)
    mx, my, mxy = f.m
    u = mx * c * c + my * s * s + 2 * mxy * c * s
    v = mx * s * s + my * c * c - 2 * mxy * c * s
    uv = (my - mx) * c * s + mxy * (c * c - s * s)
    if top:
        u, v, uv = -u, -v, -uv
    m = slab_strength.wood(u, v, uv)[0].max(0)
    m = np.where(m > slabs._plain(f), m, 0.0)
    need, _p, _x = slabs.steel_for(f, m, d)
    return np.where(f.inner, need, 0.0)


def _strong(steel: str) -> float:
    return code.YIELD[steel] / code.YIELD["CA-50"]


def pick(bars, area: float, h: float, most: float | None = None,
         first: tuple | None = None) -> list[tuple]:
    """The ways to give ``area`` of CA-50 a metre, the least first:
    ``(steel, d, apart)``."""
    out = []
    for steel, d in bars:
        if d > h / 8 + 1e-6:
            continue
        cap = min(most or code.slab_apart(h, d), code.slab_apart(h, d)
                  if most is None else most)
        want = code.area(d) * _strong(steel) / max(area, 1e-9)
        fits = [s for s in APART if s <= min(cap, want) + 1e-6]
        if most and want >= most:
            fits.append(most)
        if fits:
            out.append((steel, d, max(fits)))
    if first:
        same = [b for b in out if (b[0], b[1]) == tuple(first)]
        out = same or out
    return sorted(out, key=lambda b: (code.area(b[1]) / b[2] * _strong(
        b[0]), b[1]))


def _reach(floor: Floor, f: Field, past: float) -> Polygon:
    """Where the bars of the bottom of a panel may lie: ``past`` the axes of
    what holds it, within the outer faces of that and of the slab less the
    cover."""
    grown = f.area.buffer(past, join_style="mitre")
    held = [h.plan for h in floor.holders if h.plan.intersects(grown)]
    solid = unary_union([floor.whole.buffer(1e-4), *held]).buffer(
        -max(f.cover), join_style="mitre")
    got = grown.intersection(solid)
    # Without what is narrower than two bars: the end of a beam beside it.
    plain = got.buffer(-.10, join_style="mitre").buffer(
        .10, join_style="mitre").intersection(got)
    got = plain if plain.area > .9 * got.area else got
    if got.geom_type != "Polygon":
        got = max(shapely.get_parts(got), key=lambda g: g.area)
    return Polygon(got.exterior).simplify(.005)


def _clusters(at: np.ndarray, step: float) -> list[np.ndarray]:
    """Points near one another together."""
    left, out = set(range(len(at))), []
    while left:
        group, edge = set(), {left.pop()}
        while edge:
            k = edge.pop()
            group.add(k)
            near = [j for j in left if np.hypot(*(at[j] - at[k])) <= step]
            left -= set(near)
            edge |= set(near)
        out.append(np.array(sorted(group)))
    return out


def _step(f: Field) -> float:
    """How far apart the points of a panel are."""
    far = np.hypot(*(f.at[:, None] - f.at[None]).transpose(2, 0, 1))
    np.fill_diagonal(far, 9.0)
    return float(np.median(far.min(1))) * 1.6


def _rect(turn: float, u: tuple, v: tuple) -> Polygon:
    a = math.radians(turn)
    way = np.array(((math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))))
    return Polygon([np.array(p) @ way for p in (
        (u[0], v[0]), (u[1], v[0]), (u[1], v[1]), (u[0], v[1]))])


def _bottom(floor: Floor, f: Field, criteria) -> tuple:
    """The ways to arm the bottom of a plate: ``(one mesh, a mesh with more
    bars where it is not enough)``, each a list of sheets or None."""
    bars = criteria.bars("slab_bottom")
    rules = {**SUGGESTED["slab"], **floor.rules}
    want = {k: max(v, rules["low"] * f.h) for k, v in slabs.least_of(
        f).items()}
    main = slabs.short_way(f) % 180
    region = _reach(floor, f, slabs.PAST)
    if f.hangs:
        return _under_cantilever(floor, f, bars, region), None
    whole, spare = [], []
    under = .0
    for turn, least, other in ((main, want["main"], False), (
            (main + 90) % 180, want["other"], True)):
        best = {}
        cap = None if f.two_way or not other else code.SECONDARY_APART
        for steel, d in bars:
            deep = f.cover[0] + under + d / 2
            need = _need(f, turn, False, f.h - deep)
            most = float(need.max()) if len(need) else 0.0
            if other and not f.two_way and whole:
                least = max(least, code.SECONDARY_PART * whole[0].area)
            if other and whole:
                least = max(least, rules["other"] * whole[0].area)
            for name, area in (("whole", max(most, least)), (
                    "spare", max(least, _base(need, least)))):
                for b in pick([(steel, d)], area, f.h, cap)[:1]:
                    sheet = Sheet("low", *b, turn, region, deep, f.piece,
                                  "mesh", panel=f.name)
                    more = [] if name == "whole" or most <= area + 1e-7 \
                        else _extras(f, turn, need, sheet, bars)
                    if more is None:
                        continue
                    kg = sheet.kg + sum(m.kg for m in more)
                    if name not in best or kg < best[name][0] - 1e-6:
                        best[name] = kg, [sheet, *more]
        if "whole" not in best:
            return None, None
        whole += best["whole"][1]
        spare += best.get("spare", best["whole"])[1]
        under = max(s.d for s in best["whole"][1][:1] + best.get(
            "spare", best["whole"])[1][:1])
    if sum(s.kg for s in spare) >= WORTH * sum(s.kg for s in whole):
        spare = None
    return whole, spare


def _base(need: np.ndarray, least: float) -> float:
    """The mesh that goes all over when more bars are put where it is not
    enough: what nine tenths of the points ask for no more than."""
    some = need[need > 1e-9]
    return max(least, float(np.quantile(some, .5)) if len(some) else 0.0)


def _extras(f, turn, need, base: Sheet, bars) -> list | None:
    """Bars between those of a mesh, where it is not enough."""
    lack = need - base.area * _strong(base.steel)
    short = np.flatnonzero(lack > 1e-7)
    if not len(short):
        return []
    out = []
    a = math.radians(turn)
    axes = np.array(((math.cos(a), -math.sin(a)), (math.sin(a), math.cos(
        a))))
    step = _step(f)
    for group in _clusters(f.at[short], step):
        at = f.at[short[group]] @ axes
        area = float(lack[short[group]].max())
        got = pick([(base.steel, base.d)], area, f.h, base.apart) or pick(
            bars, area, f.h, base.apart)
        if not got:
            return None
        steel, d, apart = got[0]
        hold = code.basic_anchorage(f.concrete, steel, d, base.face == "low"
                                    or slabs.top_bond(f.h))
        far = max(hold, 10 * d) + 1.5 * f.h
        rect = _rect(turn, (at[:, 0].min() - far, at[:, 0].max() + far),
                     (at[:, 1].min() - step / 2, at[:, 1].max() + step / 2))
        region = rect.intersection(base.region)
        if region.geom_type != "Polygon" or region.is_empty:
            region = base.region
        out.append(Sheet(base.face, steel, d, apart, turn, region, base.deep,
                         f.piece, "more", panel=f.name))
    return out


def _under_cantilever(floor, f, bars, region) -> list | None:
    """The bars under a cantilever that hold its weight if it breaks (20.6),
    along it, and a light mesh the other way."""
    side = slabs.root_of(floor, f)
    if side is None:
        return None
    turn = math.degrees(math.atan2(*side.way[::-1])) + 90
    keep = 1.02 * f.lasting * f.area.area / side.long / code.fyd("CA-50")
    got = pick(bars, max(keep, 1e-6), f.h)
    if not got:
        return None
    steel, d, apart = got[0]
    hold = code.basic_anchorage(f.concrete, steel, d, True)
    grown = _reach(floor, f, max(side.half + hold, slabs.PAST))
    first = Sheet("low", steel, d, apart, turn % 180, grown, f.cover[0]
                  + d / 2, f.piece, "keep", panel=f.name)
    s2, d2 = bars[0]
    apart = min(.20, code.area(d2) * _strong(s2) / code.SECONDARY_LEAST)
    return [first, Sheet("low", s2, d2, max(s for s in APART if s <= apart
                                            + 1e-6), (turn + 90) % 180,
                         region, f.cover[0] + d + d2 / 2, f.piece, "mesh",
                         panel=f.name)]


# ---- the top ------------------------------------------------------------------------------------

def _profile(f: Field, side, sign: int, d: float) -> tuple:
    """What the top asks for square to a side, by the distance from its axis,
    in its middle half: the corners ask for theirs by themselves."""
    far = f.spans[0] * (1.05 if f.hangs else .55)
    offs = np.arange(side.half, max(far, side.half + .10), .10)
    way = side.way
    across = np.array((-way[1], way[0])) * sign
    long = side.long
    u = np.linspace(min(.10, long / 4), long - min(.10, long / 4), max(
        int(long / .35), 3))
    turn = math.degrees(math.atan2(across[1], across[0]))
    need = _need(replace(f, inner=np.ones(len(f.at), bool)), turn, True, d)
    middle = []
    for o in offs:
        at = np.array(side.a) + u[:, None] * way + across * o
        inside = shapely.contains_xy(f.area.buffer(1e-3), *at.T)
        got = np.where(inside, slabs.near(f.at, need, at), 0.0)
        middle.append(float(got[(u > .25 * long) & (u < .75 * long)].max(
            initial=0.0)))
    return offs, np.array(middle)


def _top(floor: Floor, criteria, first=None) -> tuple:
    """The bars on top over the beams and along the edges."""
    out, left = [], []
    bars = criteria.bars("slab_top")
    rules = {**SUGGESTED["slab"], **floor.rules}
    step = rules["step"]
    for side in floor.sides:
        both = [(floor.field(n) if n else None, sign) for n, sign in (
            (side.left, 1), (side.right, -1))]
        plates = [f for f, _s in both if f is not None and not f.joists
                  and not f.why]
        if not plates:
            continue
        host = max(plates, key=lambda f: f.h)
        thin = min(plates, key=lambda f: f.h)
        goes = len(plates) == 2
        hangs = any(f.hangs for f in plates)
        d0 = min(f.h - f.cover[1] for f in plates) - .005
        reach, area = [], 0.0
        for f, sign in both:
            if f is None or f.joists or f.why:
                reach.append(None)
                continue
            offs, middle = _profile(f, side, sign, d0)
            area = max(area, float(middle.max()))
            some = offs[middle > 1e-7]
            reach.append((f, float(some.max()) if len(some) else side.half))
        least = max(max(slabs.least_of(f)["top" if goes or hangs else
                                          "edge"], rules["top"] * f.h)
                    for f in plates)
        got = pick(bars, max(area, least), thin.h, first=first)
        if not got:
            left.append(side.beam)
            continue
        steel, d, apart = got[0]
        hold = code.basic_anchorage(thin.concrete, steel, d,
                                    slabs.top_bond(thin.h))
        # Down to the cover of the slab each end is in.
        legs = [_leg(p or host, d) for p in (item and item[0]
                                             for item in reach)]
        if goes and not rules["fold"]:
            legs = [0.0, 0.0]
        ends = []
        for k, item in enumerate(reach):
            if item is None:              # turned down into the beam
                holder = next((h for h in floor.holders if h.name
                               == side.beam), None)
                ends.append(side.half - (max(host.cover) if holder else 0))
                continue
            f, zero = item
            if f.hangs:
                ends.append(f.spans[0] + side.half - max(f.cover)
                            if not goes else _tip(f, side, both[k][1])
                            - max(f.cover))
                continue
            far = max(zero + 1.5 * d0 + max(.7 * hold, 10 * d),
                      side.half + max(slabs.EDGE_REACH, 0 if goes else
                                      rules["rim"]) * f.spans[0])
            if goes:
                far = max(far, max(.25, rules["over"]) * f.spans[0]
                          if not hangs else 0.0)
            if hangs:                     # as far in as it hangs, at least
                other = next(o for o, _s in both if o is not None
                             and o.hangs)
                far = max(far, 1.5 * other.spans[0])
            ends.append(math.ceil(min(far, _tip(f, side, both[k][1]))
                                  / step - 1e-6) * step)
        way = side.way
        across = np.array((-way[1], way[0]))
        a, b = np.array(side.a), np.array(side.b)
        region = Polygon([a + across * ends[0], b + across * ends[0],
                          b - across * ends[1], a - across * ends[1]])
        turn = math.degrees(math.atan2(across[1], across[0])) % 180
        use = "support" if goes else "edge"
        name = " | ".join(f.name for f in plates)
        deep = host.cover[1] + d / 2
        # They run to where ``turn`` looks.
        far, near = legs if across @ (math.cos(math.radians(turn)), math.sin(
            math.radians(turn))) > 0 else legs[::-1]
        out.append(Sheet("high", steel, d, apart, turn, region, deep,
                         host.piece, use, near, name, leg_far=None
                         if abs(near - far) < 1e-4 else far))
        s2, d2, apart2 = HOLD
        if hangs:                         # those of a cantilever count
            hung = next(f for f in plates if f.hangs)
            want = max(code.SECONDARY_LEAST, code.SECONDARY_PART * code.area(
                d) / apart * _strong(steel), .5 * slabs.least_of(hung)["top"])
            s2, d2, apart2 = pick(bars, want * 1.002, host.h,
                                  code.SECONDARY_APART)[0]
        out.append(Sheet("high", s2, d2, apart2, (turn + 90) % 180, region,
                         deep + d / 2 + d2 / 2, host.piece, "hold", 0.0,
                         name))
    return out, left


def _flanges(floor: Floor, sheets, criteria) -> list:
    """Bars across the beams whose slab is their flange, where those there do
    not hold it to them (18.3.7)."""
    out = []
    for side in floor.sides:
        ask = floor.asks.get(side.beam, 0.0)
        lack = ask * 1.02 - slabs.crossing(floor, mats(floor, sheets), side)
        fields = [floor.field(n) for n in (side.left, side.right) if n]
        fields = [f for f in fields if not f.why]
        if ask <= 0 or lack <= 1e-7 or not fields:
            continue
        host = max(fields, key=lambda f: f.h)
        got = pick(criteria.bars("slab_top"), max(lack, .5e-4), host.h, .33)
        if not got:
            continue
        steel, d, apart = got[0]
        far = side.half + code.basic_anchorage(host.concrete, steel, d, True)
        way = side.way
        out_ = np.array((-way[1], way[0]))
        a, b = np.array(side.a), np.array(side.b)
        ends = [far if n else side.half - max(host.cover) for n in (
            side.left, side.right)]
        region = Polygon([a + out_ * ends[0], b + out_ * ends[0],
                          b - out_ * ends[1], a - out_ * ends[1]])
        out.append(Sheet(
            "high", steel, d, apart, math.degrees(math.atan2(
                out_[1], out_[0])) % 180, region, host.cover[1] + d / 2,
            host.piece, "flange", 0.0 if all((side.left, side.right))
            else _leg(host, d), " | ".join(f.name for f in fields)))
    return out


def _leg(f: Field, d: float) -> float:
    """How far the bars of the top turn down: to the cover of the bottom."""
    return max(math.floor((f.h - sum(f.cover) - d - .002) * 200) / 200, .03)


def _tip(f: Field, side, sign: int) -> float:
    """How far a panel goes from a side."""
    across = np.array((-side.way[1], side.way[0])) * sign
    at = np.array(f.area.exterior.coords)
    return float(((at - side.a) @ across).max())


def _over_columns(floor: Floor, criteria) -> tuple:
    """The bars on top of columns without beams, and those below that go
    through them (19.5.4)."""
    out, left = [], []
    bars = sorted({*criteria.bars("slab_top"), *criteria.bars(
        "slab_bottom")}, key=lambda b: b[1])
    posts = [p for p in floor.posts if not p.born]
    for post in posts:
        f = floor.field(post.panel)
        c = np.array(post.plan.centroid.coords[0])
        edge = f.cover[1]
        reach = _reach(floor, f, 0.0)
        for k, turn in enumerate((f.turn, f.turn + 90)):
            a = math.radians(turn)
            way = np.array((math.cos(a), math.sin(a)))
            beside = np.array((-way[1], way[0]))
            u, v = (f.at - c) @ way, (f.at - c) @ beside
            half = [float(np.ptp(np.array(post.plan.exterior.coords) @ w))
                    / 2 for w in (way, beside)]
            deep = edge + .010 * (k + .5)
            need = _need(f, turn, True, f.h - deep)
            far = .5 * min((post.plan.centroid.distance(o.plan.centroid)
                            for o in posts if o is not post),
                           default=2 * f.spans[0])
            mine = (np.abs(u) < far) & (np.abs(v) < far) & (need > 1e-7)
            band = half[1] + 1.5 * f.h
            for low, high in ((-band, band), (band, far), (-far, -band)):
                here = mine & (v >= low - 1e-9) & (v <= high + 1e-9)
                if not here.any():
                    continue
                area = max(float(need[here].max()), slabs.least_of(f)[
                    "top" if low < 0 < high else "edge"])
                got = pick(bars, area, f.h)
                if not got:
                    left.append(post.name)
                    continue
                steel, d, apart = got[0]
                hold = code.basic_anchorage(f.concrete, steel, d,
                                            slabs.top_bond(f.h))
                more = 1.5 * f.h + max(.7 * hold, 10 * d)
                side = _step(f) / 2
                rect = _rect(turn, (
                    float(u[here].min()) + c @ way - more, float(
                        u[here].max()) + c @ way + more), (
                            max(float(v[here].min()) - side, low) + c
                            @ beside, min(float(v[here].max()) + side, high)
                            + c @ beside))
                region = rect.intersection(reach)
                if region.geom_type != "Polygon" or region.area < 1e-3:
                    continue
                out.append(Sheet(
                    "high", steel, d, apart, turn % 180, region, deep,
                    f.piece, "column", _leg(f, d),
                    f.name))
            out += _through(f, post, turn, way, half, reach)
    return out, left


def _mended(floor: Floor, d: Design, bars, criteria) -> None:
    """More bars where some points still ask for more than there is: the
    corners, mostly, whose twist pulls the top; and the ribs pulled below
    near their ends, where their bars are not held whole yet."""
    grown: dict = {}
    for _turn in range(8):
        judge(floor, d)
        found = False
        for f in floor.fields:
            if f.name not in d.verdict.maps or _turn > 3 and not f.joists:
                continue
            if f.joists:
                if f.joists[0].rib is None:
                    continue
                low, at, bad = d.verdict.maps[f.name][1], 0, False
                more = grown.setdefault(f.name, [1.0] * len(f.joists))
                for k, j in enumerate(f.joists):
                    used = float(low[at:at + len(j.x)].max())
                    at += len(j.x)
                    if 1.001 < used < 3:
                        # Thicker, it takes as much longer to hold.
                        more[k] *= max(used ** 2 * 1.02, 1.10)
                        bad = True
                got = _waffled(floor, f, criteria, more) if bad else None
                if got is not None:
                    found = True
                    d.sheets = [s for s in d.sheets if not (
                        s.panel == f.name and s.use == "joist"
                        and s.face == "low")] + [
                            s for s in got if s.use == "joist"]
                continue
            at, *used = d.verdict.maps[f.name]
            for top, part in ((False, used[0]), (True, used[1])):
                bad = np.flatnonzero(part > 1.001)
                if len(bad):
                    d.sheets += _patches(floor, f, at, bad, top, bars[top])
                    found = True
        if not found:
            return


def _as_high(floor: Floor, f: Field) -> Polygon:
    """Where the bars on top of a panel may go on: over what holds it and
    into the panels beside it that are as high."""
    top = floor.z[f.piece][1]
    flat = [o.area for o in floor.fields
            if abs(floor.z[o.piece][1] - top) < .01]
    held = [h.plan for h in floor.holders if any(
        h.plan.intersects(a) for a in flat)]
    got = unary_union([*(a.buffer(1e-3) for a in flat), *held]).buffer(
        -max(f.cover), join_style="mitre")
    return next((g for g in shapely.get_parts(got)
                 if g.intersects(f.area)), f.area)


def _patches(floor, f, at, bad, top: bool, bars) -> list[Sheet]:
    out = []
    step = _step(f)
    region = _as_high(floor, f) if top else _reach(floor, f, slabs.PAST)
    for group in _clusters(at[bad], step):
        here = bad[group]
        for k, turn in enumerate((f.turn, f.turn + 90)):
            deep = f.cover[1 if top else 0] + .006 + .012 * k
            # By the moments they are held against, gone along (18.3.2.3.1),
            # of the directions nearer to these bars than to the others.
            most = f.shifted[top][0]
            mine = np.abs((slabs.WAYS - turn + 90) % 180 - 90) <= 45
            gone, _p, _x = slabs.steel_for(f, np.maximum(
                most[mine][:, here].max(0), 0.0), f.h - deep)
            need = max(float(_need(f, turn, top, f.h - deep)[here].max()),
                       float(np.max(gone)))
            got = pick(bars, max(need, .3e-4), f.h)
            if not got:
                continue
            steel, d, apart = got[0]
            a = math.radians(turn)
            axes = np.array(((math.cos(a), -math.sin(a)), (math.sin(a),
                                                           math.cos(a))))
            uv = at[here] @ axes
            far = code.basic_anchorage(f.concrete, steel, d, True) + f.h
            rect = _rect(turn, (uv[:, 0].min() - far, uv[:, 0].max() + far), (
                uv[:, 1].min() - step / 2, uv[:, 1].max() + step / 2)
                ).intersection(region)
            if rect.geom_type == "Polygon" and rect.area > .01:
                out.append(Sheet(
                    "high" if top else "low", steel, d, apart, turn % 180,
                    rect, deep, f.piece, "more", _leg(f, d) if top
                    else 0.0, f.name))
    return out


def _through(f, post, turn, way, half, reach) -> list:
    """The bars of the bottom that go over a column and hang the floor if it
    punches."""
    need = 1.5 * post.keep / code.fyd("CA-50") * 1.02
    c = np.array(post.plan.centroid.coords[0])
    beside = np.array((-way[1], way[0]))
    wide = 2 * (half[1] - f.cover[0]) - .02
    # Those of an edge end in the column on one side: one face for two.
    out = []
    for d in (.010, .0125, .016, .020):
        if d > f.h / 8 + 1e-6:
            break
        hold = code.basic_anchorage(f.concrete, "CA-50", d, True)
        long = half[0] + 2 * f.h + hold
        rect = _rect(turn, (c @ way - long, c @ way + long), (
            c @ beside - wide / 2, c @ beside + wide / 2))
        region = rect.intersection(reach)
        if region.geom_type != "Polygon":
            return []
        faces = sum(region.distance(Point(c + s * way * (half[0] + .10)))
                    < .01 for s in (-1, 1))
        # Half of it each way, a little more where they are fewer.
        whole = sum(1 for s in (-1, 1) for w in (way, beside) if reach
                    .buffer(.02).contains(Point(c + s * w * (max(half)
                                                             + .15))))
        count = max(math.ceil(need / whole / code.area(d) - 1e-6), 2)
        apart = wide / count
        out = [Sheet("low", "CA-50", d, round(apart, 4), turn % 180, region,
                     f.cover[0] + d / 2, f.piece, "keep", panel=f.name)]
        if apart >= d + code.clear_between(d, .019) - 1e-6 and faces:
            break
    return out


def _ringed(floor: Floor, sheets, criteria) -> tuple:
    """The bars against punching each column asks for: the lightest that
    serve, None in ``left`` where the slab is too thin."""
    rings, left = {}, []
    on = mats(floor, sheets)
    for post in floor.posts:
        f = floor.field(post.panel)
        d = f.h - max(f.cover) - .010
        if post.born and not any(
                c.result == slabs.FAIL
                for c in slabs.punched(floor, post, on).rows):
            continue                      # the concrete alone takes it
        apart = math.floor(slab_strength.RING * d / .01) * .01
        found = None
        for steel, t in criteria.bars("slab_shear"):
            if t > f.h / 20 + 1e-6:       # 20.4, Amendment 1
                break
            for legs in range(8, 41, 4):
                for count in (3, 4, 5, 6):
                    got = Rings(t, steel, count, legs, apart)
                    rows = slabs.punched(floor, post, on, got).rows
                    bad = [c.name for c in rows if c.result == slabs.FAIL
                           and not c.name.startswith("Bottom")]
                    if not bad:
                        found = got
                        break
                    if bad != ["Punching: past the last bars"]:
                        break
                if found or bad == ["Punching: struts at the face of the "
                                    "column"]:
                    break
            if found:
                break
        if found is None:
            left.append(post.name)
        else:
            rings[post.name] = found
    return rings, left


# ---- edges and openings --------------------------------------------------------------------------

def _trimmed(floor: Floor, sheets) -> list[Drawn]:
    """What goes round the openings — on each side half of what they cut —
    and at the edges nothing holds, which bars in U close (20.2)."""
    out: list[Drawn] = []
    for hole in floor.holes:
        f = min((f for f in floor.fields if not f.joists), key=lambda f:
                f.area.distance(hole), default=None)
        if f is None or f.area.distance(hole) > .05:
            continue
        low, _high = floor.z[f.piece]
        for s in sheets:
            if s.face != "low" or s.use != "mesh" or s.panel != f.name:
                continue
            a = math.radians(s.turn)
            way = np.array((math.cos(a), math.sin(a)))
            beside = np.array((-way[1], way[0]))
            at = np.array(hole.exterior.coords)
            u, v = at @ way, at @ beside
            cut = float(np.ptp(v)) * s.area
            many = max(math.ceil(cut / 2 / code.area(s.d) - 1e-6), 1)
            hold = code.basic_anchorage(f.concrete, s.steel, s.d, True)
            lines = []
            for edge, sign in ((v.min(), -1), (v.max(), 1)):
                for k in range(many):
                    off = edge + sign * (f.cover[0] + s.d + k * .05)
                    p, q = (way * x + beside * off for x in (
                        u.min() - max(hold, 2 * f.h), u.max() + max(
                            hold, 2 * f.h)))
                    line = LineString([p, q]).intersection(
                        floor.whole.buffer(-f.cover[0]))
                    for g in shapely.get_parts(line):
                        if g.length > .30:
                            lines.append([(*c, low + s.deep) for c in
                                          np.array(g.coords)[[0, -1]]])
            if lines:
                out.append(Drawn(s.steel, s.d, lines, f.piece, "hole"))
        out += _closed(floor, f, hole.exterior)
    for f in floor.fields:
        if not f.joists and not f.why:
            out += _closed(floor, f, floor.whole.exterior
                           if floor.whole.geom_type == "Polygon" else None)
        elif f.joists and not f.why:
            out += _rim(floor, f)
    return out


def _rim(floor: Floor, f: Field) -> list[Drawn]:
    """Two bars along the edges and the openings of a floor of joists that
    nothing holds, one over the other: the rib that closes it, which is not
    worked out as a beam."""
    held = unary_union([h.plan for h in floor.holders]).buffer(.03)
    room = floor.whole.buffer(-f.cover[0] - .02, join_style="mitre")
    free = room.boundary.intersection(f.area.buffer(.02)).difference(
        held.buffer(f.cover[0] + .02))
    low, high = floor.z[f.piece]
    hold = code.basic_anchorage(f.concrete, *RIM, True)
    lines = []
    for g in shapely.get_parts(shapely.line_merge(free) if free.geom_type
                               == "MultiLineString" else free):
        if g.geom_type != "LineString" or g.length < .30:
            continue
        at = np.array(g.coords)
        for p, q in zip(at, at[1:]):
            long = math.dist(p, q)
            if long < .30:
                continue
            way = (q - p) / long
            # Into what holds its ends, or past the corner.
            p, q = p - way * min(hold, .30), q + way * min(hold, .30)
            cut = LineString([p, q]).intersection(floor.whole.buffer(
                -f.cover[0]).union(held))
            for part in shapely.get_parts(cut):
                if part.length > .30:
                    ends = np.array(part.coords)[[0, -1]]
                    lines += [[(*map(float, e), z) for e in ends] for z in (
                        low + f.cover[0] + RIM[1] / 2 + .008,
                        high - f.cover[1] - RIM[1] / 2 - .012)]
    return [Drawn(*RIM, lines, f.piece, "rim")] if lines else []


def _closed(floor, f, ring) -> list[Drawn]:
    """Bars in U along the parts of ``ring`` beside a panel that nothing
    holds."""
    if ring is None:
        return []
    held = unary_union([h.plan for h in floor.holders]).buffer(.03)
    free = ring.intersection(f.area.buffer(.03)).difference(held)
    low, high = floor.z[f.piece]
    a, b = low + f.cover[0] + .010, high - f.cover[1] - .008
    if b - a < .03:
        return []
    lines = []
    solid = floor.whole
    for g in shapely.get_parts(shapely.line_merge(free)
                               if free.geom_type != "LineString" else free):
        if g.length < .30:
            continue
        at = np.array(g.coords)
        for p, q in zip(at, at[1:]):
            long = math.dist(p, q)
            if long < .30:
                continue
            way = (q - p) / long
            into = np.array((-way[1], way[0]))
            if not solid.contains(Point((p + q) / 2 + into * .05)):
                into = -into
            n = max(int(long / .20), 1)
            for k in range(n):
                c = p + way * (long * (k + .5) / n)
                e, i = c + into * f.cover[0], c + into * (f.cover[0]
                                                         + 2 * f.h)
                lines.append([(*i, a), (*e, a), (*e, b), (*i, b)])
    return [Drawn("CA-60", .005, lines, f.piece, "edge", .20)] if lines \
        else []


def _studs(floor: Floor, rings: dict) -> list[Drawn]:
    """The bars against punching: upright, bent at both ends over the bars of
    the mesh, ring by ring."""
    out = []
    for post in floor.posts:
        got = rings.get(post.name)
        if got is None:
            continue
        f = floor.field(post.panel)
        low, high = floor.z[f.piece]
        a, b = low + f.cover[0] + got.d / 2, high - f.cover[1] - got.d / 2
        d = f.h - max(f.cover) - .010
        lines = []
        for k in range(got.count):
            ring = post.plan.buffer(slab_strength.FIRST * d + k * got.apart,
                                    8).exterior
            inside = ring.intersection(floor.whole.buffer(-f.cover[0]))
            parts = [g for g in shapely.get_parts(inside) if g.length > .02]
            long = sum(g.length for g in parts)
            for g in parts:
                n = max(round(got.legs * g.length / long), 1)
                for j in range(n):
                    s = g.length * (j + .5) / n
                    p, q = (np.array(g.interpolate(x).coords[0]) for x in (
                        s, min(s + .01, g.length)))
                    way = (q - p) / max(math.dist(p, q), 1e-9)
                    e = p + way * max(10 * got.d, .05)
                    lines.append([(*e, a), (*p, a), (*p, b), (*e, b)])
        out.append(Drawn(got.steel, got.d, lines, f.piece, "ring",
                         got.apart))
    return out


# ---- joists --------------------------------------------------------------------------------------------

def _joisted(floor: Floor, f: Field, criteria) -> list | None:
    """The bars of a floor of joists: those of each joist, over what the
    girder it is made with brings; and the mesh of the topping."""
    if f.joists[0].rib is not None:
        return _waffled(floor, f, criteria)
    rib = slabs.rib_of(f)
    base = _girder(floor, f)
    axes = f.ribs if f.ribs is not None else slabs.evenly(
        f, math.radians(f.turn), rib["pitch"])
    out = []
    for d in (.9 * f.h,):
        low = np.zeros(len(axes))
        high = np.zeros(len(axes))
        for j in f.joists:
            part = rib["pitch"] / j.wide * f.more
            mid = LineString([j.a, j.b])
            near = [k for k, line in enumerate(axes) if LineString(
                line).centroid.distance(mid) <= j.wide / 2 + 1e-6 or
                LineString(line).distance(mid) < rib["pitch"] / 2]
            for m, kept, flange in (
                    (float(j.m.max()), low, (rib["pitch"], rib["top"])),
                    (float(-j.m.min()), high, None)):
                if m * part <= .02:
                    continue
                a, _p, _x = slabs.steel_for(f, m * part, d, width=rib[
                    "web"]) if flange is None else slabs.cs.flexure(
                        f.concrete, code.fyd("CA-50"), m * part, rib["web"],
                        d, flange=flange)
                kept[near] = np.maximum(kept[near], float(a))
    have = sum(m.area * _strong(m.steel) for m in base) * rib["pitch"]
    least = code.least_ratio(f.concrete) * rib["web"] * f.h
    room = max(int((rib["web"] - .02) / .03), 1)
    for want, face, use in ((low, "low", "rib_low"), (high, "high",
                                                      "rib_top")):
        sizes = criteria.bars(use)
        for level in sorted({round(math.ceil(v * 1e5) / 1e5, 6)
                             for v in want}):
            mine = [k for k, v in enumerate(want) if round(math.ceil(
                v * 1e5) / 1e5, 6) == level]
            need = max(level * 1.05, least if face == "low" else 0) - (
                have if face == "low" else 0.0)
            if need <= 1e-7 or face == "high" and level <= 1e-7:
                continue
            got = next(((s, d, n) for n in range(1, room + 1)
                        for s, d in sizes if n * code.area(d) * _strong(s)
                        >= need), None)
            if got is None:
                return None
            steel, d, n = got
            deep = (f.cover[0] if face == "low" else f.cover[1]) + d / 2 + (
                .010 if face == "low" else 0.0)
            lines = []
            for k in mine:
                p, q = (np.array(v, float) for v in axes[k])
                way = (q - p) / math.dist(p, q)
                beside = np.array((-way[1], way[0]))
                for i in range(n):
                    off = beside * ((i - (n - 1) / 2) * .03)
                    lines.append((p + off, q + off))
            out.append(Sheet(
                face, steel, d, rib["pitch"] / n, f.turn % 180, f.area, deep,
                f.piece, "joist", 0.0, f.name, np.array(lines)))
    return out + _capped(floor, f)


def _capped(floor: Floor, f: Field) -> list:
    """The mesh of the topping, both ways."""
    out = []
    region = _reach(floor, f, slabs.PAST)
    steel, d = "CA-60", .005
    apart = max(s for s in APART if s <= min(.33, code.area(d)
                                             / slabs.least_topping(f)[0])
                + 1e-6)
    for k, turn in enumerate((f.turn, f.turn + 90)):
        out.append(Sheet("high", steel, d, apart, turn % 180, region,
                         f.cover[1] + d * (k + .5), f.piece, "mesh", 0.0,
                         f.name))
    return out


def _waffled(floor: Floor, f: Field, criteria, more=()) -> list | None:
    """The bars below of the ribs both ways, by the most of each — ``more``
    times that, by rib — and the mesh of the topping."""
    sizes = criteria.bars("rib_low")
    out, tall = [], .0
    for way in dict.fromkeys(_turn_of(j) for j in f.joists):
        mine = [(j, x) for j, x in zip(f.joists, more or [1.0] * len(
            f.joists)) if _turn_of(j) == way]
        rib = mine[0][0].rib
        d = min(.9 * f.h, f.h - f.cover[0] - .016 - tall)
        room = max(int((rib["web"] - .02) / .03), 1)
        least = code.least_ratio(f.concrete) * rib["web"] * f.h
        rows: dict = {}
        for j, times in mine:
            m = max(float(j.m.max()), 0.0) * rib["pitch"] * f.more
            a, _p, _x = slabs.cs.flexure(
                f.concrete, code.fyd("CA-50"), m, rib["web"], d,
                flange=(rib["pitch"], rib["top"]))
            need = max(float(a) * 1.05, least) * times
            got = next(((s, b, n) for n in range(1, room + 1)
                        for s, b in sizes if n * code.area(b) * _strong(s)
                        >= need), None)
            if got is None:
                return None
            rows.setdefault(got, []).append(j)
        for (steel, b, n), some in rows.items():
            lines = np.array([line for j in some for line in _beside(
                j, n, .03)])
            out.append(Sheet(
                "low", steel, b, rib["pitch"] / n, way, f.area, f.cover[0]
                + .008 + tall + b / 2, f.piece, "joist", min(
                    math.floor((f.h - sum(f.cover) - .04) * 100) / 100,
                    10 * b), f.name, lines))
        tall = max(b for _s, b, _n in rows)
    return out + _capped(floor, f)


def _turn_of(j) -> float:
    return round(math.degrees(math.atan2(j.b[1] - j.a[1], j.b[0] - j.a[0]))
                 % 180, 2) % 180


def _beside(j, n: int, gap: float, low: float = 0.0, high=None) -> list:
    """``n`` bars side by side along a rib, from ``low`` to ``high``."""
    p, q = np.array(j.a, float), np.array(j.b, float)
    way = (q - p) / math.dist(p, q)
    beside = np.array((-way[1], way[0]))
    end = math.dist(p, q) if high is None else high
    return [(p + way * low + beside * off, p + way * end + beside * off)
            for off in (np.arange(n) - (n - 1) / 2) * gap]


def _rib_tops(floor: Floor, f: Field, sheets, criteria) -> list:
    """Bars on top of the ribs of a floor with ribs both ways, in its
    topping, where those there do not take what hogs."""
    on = [m for m in mats(floor, sheets) if m.top]
    out = []
    sizes = criteria.bars("rib_top")
    groups: dict = {}
    for j in f.joists:
        rib = j.rib
        ask = np.maximum(-j.m.min(0) * rib["pitch"] * f.more, 0.0)
        need, _p, _x = slabs.cs.flexure(
            f.concrete, code.fyd("CA-50"), ask, np.where(
                j.solid, rib["pitch"], rib["web"]), min(
                    .9 * f.h, f.h - f.cover[1] - .020))
        need = np.where(ask > .02, need, 0.0)
        at = np.array(j.a) + (np.array(j.b) - j.a) * (
            j.x / j.x[-1])[:, None]
        have = sum((slabs.in_rib(f, j, m, at, rib["pitch"]) * _strong(
            m.steel) for m in slabs._along(j, on, True)), np.zeros(len(at)))
        bad = need > have + 1e-7
        if not bad.any():
            continue
        cuts = np.flatnonzero(np.diff(np.flatnonzero(bad)) > 1) + 1
        for run in np.split(np.flatnonzero(bad), cuts):
            lack = float((need - have)[run].max()) * 1.05
            got = next(((s, b, n) for n in range(1, int(
                rib["pitch"] / .08) + 1) for s, b in sizes
                if n * code.area(b) * _strong(s) >= lack), None)
            if got is None:
                continue
            steel, b, n = got
            lb = code.basic_anchorage(f.concrete, steel, b,
                                      slabs.top_bond(f.h))
            more, legs = lb + f.h, [0.0, 0.0]
            ends = [j.x[run[0]] - more, j.x[run[-1]] + more]
            for end, (stop, way) in enumerate((
                    (f.cover[1], -1), (j.x[-1] - f.cover[1], 1))):
                past = (ends[end] - stop) * way
                if past <= 0:
                    continue
                # On into the floor beside it, or down into what holds it.
                room = _past(floor, f, j, end)
                ends[end] = stop + way * min(past, room)
                if room < past:
                    legs[end] = _down(floor, f, j, end, lb)
            groups.setdefault((steel, b, round(rib["pitch"] / n, 4),
                               _turn_of(j), *legs), []).extend(_beside(
                                   j, n, rib["pitch"] / n, *ends))
    for (steel, b, apart, turn, leg, far), lines in groups.items():
        out.append(Sheet(
            "high", steel, b, apart, turn, f.area, f.cover[1] + .012 + b / 2,
            f.piece, "joist", leg, f.name, np.array(lines), leg_far=far))
    return out


def _past(floor: Floor, f: Field, j, end: int) -> float:
    """How far a bar on top of a rib goes on over the floor beside its panel,
    past its cover: none where there is no floor as high."""
    a, b = np.array(j.a, float), np.array(j.b, float)
    way = (b - a) / math.dist(a, b) * (1 if end else -1)
    tip = b if end else a
    top = floor.z[f.piece][1]
    line = LineString([tip, tip + way * 5])
    for o in floor.fields:
        if o is not f and abs(floor.z[o.piece][1] - top) < .01 \
                and o.area.buffer(.01).contains(Point(tip + way * .30)):
            on = [g for g in shapely.get_parts(line.intersection(
                o.area.buffer(.01))) if g.distance(Point(tip)) < .05]
            if on:
                return max(float(on[0].length) - .01, 0.0)
    return 0.0


def _down(floor: Floor, f: Field, j, end: int, lb: float) -> float:
    """The leg of a bar on top of a rib in the beam at its end: what holds it
    whole, as far as the beam is deep."""
    tip = Point(j.b if end else j.a)
    deep = max((h.height for h in floor.holders if h.kind == "beam"
                and h.plan.buffer(.02).contains(tip)), default=0.0)
    return round(max(min(math.ceil(.7 * lb * 100) / 100, deep - 2 * max(
        f.cover) - .01), 0.0), 2)


def within(f: Field, axes: np.ndarray) -> np.ndarray:
    """The parts of the axes of ribs that are in a panel."""
    out = []
    room = f.area.buffer(.05)
    for p, q in axes:
        out += [np.array(g.coords)[[0, -1]] for g in shapely.get_parts(
            LineString([p, q]).intersection(room)) if g.length > .30]
    return np.array(out) if out else np.zeros((0, 2, 2))


def _girder(floor: Floor, f: Field) -> list[Mat]:
    """The bars a joist is made with, as its type says."""
    size = (f.system or {}).get("bars")
    if not size:
        return []
    steel, d, n = size
    axes = f.ribs if f.ribs is not None else slabs.evenly(
        f, math.radians(f.turn), slabs.rib_of(f)["pitch"])
    low = floor.z[f.piece][0]
    return [Mat(False, d, steel, slabs.rib_of(f)["pitch"] / n, np.array(
        axes, float), low + f.cover[0] + d / 2, (0, 0), f.piece)]


# ---- as they are tied on the site ---------------------------------------------------------------

def _strength(s: Sheet) -> float:
    return s.area * _strong(s.steel)


def _turned(a: float, b: float) -> float:
    """How much two lines are turned from one another, degrees."""
    return abs((a - b + 90) % 180 - 90)


def _as_one(a: Sheet, b: Sheet) -> Sheet:
    """Two sheets of one direction as one: the bars of the stronger over all
    that both fill."""
    strong = a if _strength(a) >= _strength(b) - 1e-9 else b
    (u0, u1), (v0, v1) = a.spans()
    way, side = a.ways
    at = np.array(b.region.exterior.coords)[:, :2]
    u, v = at @ way, at @ side
    near, far = a.legs, b.legs if _turned(a.turn, b.turn) < 1 and b.ways[
        0] @ way > 0 else b.legs[::-1]
    # Each end as that of the one that goes farther.
    first = near[0] if u0 <= u.min() + 1e-3 else far[0]
    last = near[1] if u1 >= u.max() - 1e-3 else far[1]
    return replace(
        a, steel=strong.steel, d=strong.d, apart=strong.apart, region=_rect(
            a.turn, (min(u0, u.min()), max(u1, u.max())), (
                min(v0, v.min()), max(v1, v.max()))), leg=first,
        leg_far=None if abs(first - last) < 1e-4 else last)


def _touch(a: Sheet, b: Sheet, gap: float = .25) -> float:
    """How much of the smaller of two sheets the other fills, each ``gap``
    larger; 0 when they are apart."""
    if a.face != b.face or a.lines is not None or b.lines is not None \
            or _turned(a.turn, b.turn) > 3:
        return 0.0
    both = a.region.buffer(gap).intersection(b.region.buffer(gap)).area
    return both / max(min(a.region.area, b.region.area), 1e-6)


def _in_a_row(a: Sheet, b: Sheet) -> bool:
    """Whether two sheets on top of one panel are the same bars one after the
    other along a beam, or come from its two sides and cross."""
    if a.panel != b.panel or not _touch(a, b, .15):
        return False
    way, side = a.ways
    at = np.array(b.region.exterior.coords)[:, :2]
    u, v = at @ way, at @ side
    (u0, u1), (v0, v1) = a.spans()
    along = min(u1, u.max()) - max(u0, u.min())
    across = min(v1, v.max()) - max(v0, v.min())
    return along > .6 * min(u1 - u0, np.ptp(u)) and across > -.15 or \
        across > .8 * min(v1 - v0, np.ptp(v)) and along > .30


def _evened(floor: Floor, d: Design, criteria) -> Design | None:
    """The bars as they are tied on the site: one sort in each panel and way
    below, and on top one along the whole of what holds it, in place of some
    that change from rib to rib or that are added where a little is missing.
    None when they fail in more than those did."""
    allowed = {c.name for c in d.verdict.fails} if d.verdict else set()
    for turn in range(8):
        sheets = _ribs_evened(floor, d.sheets)
        base = [s for s in sheets if s.use != "flange"]
        joined_: list = []
        for s in sorted(base, key=lambda s: s.use == "more"):
            k = None
            if s.lines is None and s.use in ("more", "edge", "support",
                                             "hold", "mesh", "column", "keep"):
                on = [(_touch(o, s), i) for i, o in enumerate(joined_)
                      if s.use == "more" and o.panel == s.panel and o.use in (
                          "edge", "support", "hold", "mesh", "column",
                          "keep")
                      or s.use == o.use != "mesh" and s.use in (
                          "edge", "hold") and _in_a_row(o, s)]
                best = max(on, default=(0.0, 0))
                k = best[1] if best[0] > 0 else None
            if k is None:
                joined_.append(s)
                continue
            was = joined_[k]
            joined_[k] = one = _as_one(was, s)
            if turn and s.use == "more" and _strength(was) >= _strength(
                    s) - 1e-9:            # it was short as it is
                sizes = criteria.bars("slab_top" if s.face == "high"
                                      else "slab_bottom")
                got = pick(sizes, 1.07 * _strength(one), .30)
                _steel, d_, near = next((b for b in got if b[2] >= .10),
                                        (one.steel, one.d, APART[0]))
                one.steel, one.d, one.apart = _steel, d_, near
        joined_ = _within(joined_)
        # Bars that only hold others go where others lie already.
        kept = []
        for s in joined_:
            if s.use == "hold" and any(
                    o is not s and o.use in ("edge", "support", "column")
                    and _turned(o.turn, s.turn) < 3 and o.face == s.face
                    and _strength(o) >= _strength(s) - 1e-9 and o.region
                    .buffer(.02).intersection(s.region).area
                    > .9 * s.region.area for o in joined_):
                continue
            kept.append(s)
        for s in _flanges(floor, kept, criteria):
            k = next((i for i, o in enumerate(kept) if o.use in (
                "edge", "support") and _touch(o, s)), None)
            got = pick([(kept[k].steel, kept[k].d)], _strength(kept[k])
                       + _strength(s), .30, .33) if k is not None else []
            if got:                       # those there, nearer one another
                kept[k] = replace(kept[k], apart=got[0][2])
            else:
                kept.append(s)
        tried = Design(kept, _trimmed(floor, kept), dict(d.rings), None,
                       d.left)
        tried.drawn += [x for x in d.drawn if x.use not in {
            y.use for y in tried.drawn}]
        judge(floor, tried)
        if all(c.name in allowed for c in tried.verdict.fails):
            return tried
        before = len(tried.sheets)
        _mended(floor, tried, {True: criteria.bars("slab_top"),
                               False: criteria.bars("slab_bottom")}, criteria)
        if len(tried.sheets) == before:
            return None
        d = tried
    return None


def _within(sheets: list) -> list:
    """Without the sheets on top that lie in a stronger one of the same way,
    which takes their legs."""
    out: list = []
    for s in sorted(sheets, key=lambda s: -s.region.area):
        k = None if s.lines is not None or s.face == "low" else next((
            i for i, o in enumerate(out) if o.lines is None and o.panel
            == s.panel and o.face == s.face and "mesh" not in (o.use, s.use)
            and _turned(o.turn, s.turn) < 3 and _strength(o) >= _strength(s)
            - 1e-9 and o.region.intersection(s.region).area
            > .8 * s.region.area), None)
        if k is None:
            out.append(s)
        else:
            out[k] = replace(_as_one(out[k], s), use="edge" if "edge" in (
                out[k].use, s.use) else out[k].use)
    return out


def _ribs_evened(floor: Floor, sheets) -> list:
    """The bars of the ribs, one sort for all those of a panel that go one
    way; on top, for all from the first to the last that need them."""
    out = [s for s in sheets if s.use != "joist"]
    for f in floor.fields:
        mine = [s for s in sheets if s.use == "joist" and s.panel == f.name]
        if not f.joists or f.joists[0].rib is None:
            out += mine
            continue
        for turn in dict.fromkeys(s.turn for s in mine):
            pitch = f.joists[0].rib["pitch"]
            ribs = [j for j in f.joists if _turned(_turn_of(j), turn) < 1]
            here = [s for s in mine if s.turn == turn]
            low = [s for s in here if s.face == "low"]
            out += _lows_evened(low, ribs, turn, pitch)
            out += _tops_evened(f, [s for s in here if s.face == "high"],
                                ribs, turn, pitch)
    return out


def _lows_evened(low, ribs, turn: float, pitch: float) -> list:
    """Those below in the ribs of one way: one sort, or one in the ribs of
    the middle and another in those at both sides where it is worth it."""
    if not low:
        return []
    a = math.radians(turn)
    side = np.array((-math.sin(a), math.cos(a)))
    ribs = sorted(ribs, key=lambda j: float((np.array(j.a) + j.b) @ side))
    at = np.array([(np.array(j.a) + j.b) / 2 for j in ribs]) @ side
    own = [low[0]] * len(ribs)
    seen = [False] * len(ribs)
    for s in low:
        for p, q in s.lines:
            k = int(np.abs(at - float((p + q) @ side / 2)).argmin())
            if not seen[k] or _strength(s) > _strength(own[k]):
                own[k], seen[k] = s, True
    long = [math.dist(j.a, j.b) for j in ribs]
    i, e, rest = _band(own, long)
    out = []
    for some, s in ((ribs[i:e], max(own[i:e], key=_strength)), (
            [*ribs[:i], *ribs[e:]], rest)):
        if some:
            many = max(round(pitch / s.apart), 1)
            out.append(replace(s, lines=np.array([
                line for j in some for line in _beside(j, many, .03)])))
    return out


def _band(own: list, long: list) -> tuple:
    """Of ribs side by side, each with its sheet or None, those that go
    from ``i`` to ``e`` with the strongest of theirs, and the sheet of the
    rest; all of them where two sorts are not worth it."""
    n = len(own)

    def best_of(some):
        return max((s for s in some if s), key=_strength, default=None)
    top = best_of(own)
    best = _strength(top) * sum(long) * .93, 0, n, top
    for i in range(n):
        for e in range(i + 2, n + 1):
            rest = best_of([*own[:i], *own[e:]])
            if rest is None or n - e + i < 2 or i == 1 or n - e == 1:
                continue
            cost = _strength(best_of(own[i:e]) or rest) * sum(
                long[i:e]) + _strength(rest) * (sum(long[:i]) + sum(long[e:]))
            if cost < best[0]:
                best = cost, i, e, rest
    return best[1:]


def _tops_evened(f: Field, tops, ribs, turn: float, pitch: float) -> list:
    """Those on top of the ribs of one way: at each end of the panel, and
    those in its middle, one sort."""
    a = math.radians(turn)
    way = np.array((math.cos(a), math.sin(a)))
    side = np.array((-way[1], way[0]))
    ends = [sorted((float(np.array(j.a) @ way), float(np.array(j.b) @ way)))
            for j in ribs]
    at = [float((np.array(j.a) + j.b) @ side / 2) for j in ribs]
    rows: dict = {}
    for s in tops:
        for p, q in s.lines:
            legs = s.legs
            u, v = float(p @ way), float(q @ way)
            if u > v:
                u, v, legs = v, u, legs[::-1]
            k = min(range(len(ribs)), key=lambda i: abs(at[i] - float(
                (p + q) @ side / 2)))
            e = ends[k]
            kind = (u < e[0] + .3 * (e[1] - e[0]), v > e[1] - .3 * (
                e[1] - e[0]))
            rows.setdefault(kind, []).append((s, k, u - e[0], v - e[1], u, v,
                                              legs))
    out = []
    for (first, last), some in rows.items():
        places = sorted({at[r[1]] for r in some})
        where = [k for k in np.argsort(at) if places[0] - 1e-6 <= at[k]
                 <= places[-1] + 1e-6]
        own = [max((r[0] for r in some if r[1] == k), key=_strength,
                   default=None) for k in where]
        i, e_, rest = _band(own, [1.0] * len(own))
        inner = max((s for s in own[i:e_] if s), key=_strength, default=rest)
        # How far from the end of the rib they begin and end.
        begin = min(r[2] for r in some) if first else min(r[4] for r in some)
        stop = max(r[3] for r in some) if last else None
        reach = max(r[5] - ends[r[1]][0] for r in some)
        back = min(r[4] - ends[r[1]][1] for r in some)
        legs = [max(r[6][i] for r in some) for i in (0, 1)]
        for top, mine in ((inner, where[i:e_]), (rest, [
                *where[:i], *where[e_:]])):
            n, lines = max(round(pitch / top.apart), 1), []
            for k in mine:
                e, v = ends[k], at[k]
                u0 = e[0] + begin if first else e[1] + back if last \
                    else begin
                u1 = e[1] + stop if last else e[0] + reach
                lines += [(way * u0 + side * (v + off), way * u1 + side * (
                    v + off)) for off in (np.arange(n) - (n - 1) / 2)
                    * pitch / n]
            if lines:
                out.append(replace(
                    top, lines=np.array(lines), leg=legs[0], leg_far=None
                    if abs(legs[0] - legs[1]) < 1e-4 else legs[1]))
    return out


# ---- the whole storey --------------------------------------------------------------------------------------

def options(floor: Floor, criteria) -> dict:
    """``{name: Design}``: ``mesh``, one mesh in each panel; ``more``, a
    lighter one with more bars where it is not enough."""
    chosen = criteria["standard"].get("slab") or {}
    first = tuple(chosen["first"]) if chosen.get("first") else None
    lows: dict = {"mesh": [], "more": []}
    left = []
    for f in floor.fields:
        if f.why:
            continue
        if f.joists:
            got = _joisted(floor, f, criteria)
            both = got, None
        else:
            both = _bottom(floor, f, criteria)
        if both[0] is None:
            left.append(f.name)
            continue
        lows["mesh"] += both[0]
        lows["more"] += both[1] or both[0]
    tops, short = _top(floor, criteria, first)
    over, thin = _over_columns(floor, criteria)
    out = {}
    bars_high, bars_low = (criteria.bars(k) for k in ("slab_top",
                                                      "slab_bottom"))
    for name, low in lows.items():
        sheets = [*low, *tops, *over]
        for f in floor.fields:
            if f.joists and f.joists[0].rib is not None:
                sheets += _rib_tops(floor, f, sheets, criteria)
        sheets += _flanges(floor, sheets, criteria)
        tried = Design(sheets, _trimmed(floor, sheets))
        _mended(floor, tried, {True: bars_high, False: bars_low}, criteria)
        sheets = tried.sheets
        rings, bare = _ringed(floor, sheets, criteria)
        out[name] = Design(sheets, [*tried.drawn, *_studs(floor, rings)],
                           rings, None, [*left, *short, *thin, *bare])
        if lows["more"] == lows["mesh"]:
            break
    return out


def design(floor: Floor, criteria, prices: dict | None = None
           ) -> Design | None:
    """The bars of a storey: the cheapest that passes, or the least short."""
    found = options(floor, criteria)
    chosen = (criteria["standard"].get("slab") or {}).get("choose")
    even = (criteria["standard"].get("slab") or {}).get("even", True)
    tried = []
    for name in sorted(found, key=lambda n: (n != chosen, found[n].cost(
            prices))):
        d = found[name]
        judge(floor, d)
        if not d.verdict.fails:
            return (_evened(floor, d, criteria) if even else None) or d
        tried.append(d)
    d = min(tried, key=lambda d: len(d.verdict.fails), default=None)
    return d and ((_evened(floor, d, criteria) if even else None) or d)


# ---- in the model --------------------------------------------------------------------------------------------

def placed(floor: Floor, d: Design, types: dict, stock: float) -> list:
    """The sets the engine is given (``rebar_place``); those longer than the
    bars that are sold say how long their laps are (``lap``)."""
    out = []
    by = {f.piece: f for f in floor.fields}

    def drawn(host, lines) -> list:
        f = by[host]
        return [[[round(float(x), 4), round(float(y), 4), round(float(
            z + f.rise(x, y)), 4)] for x, y, z in line] for line in lines]
    for s in d.sheets:
        row = {"host": s.host, "type": types[s.steel, s.d],
               "cover": round(s.deep - s.d / 2, 4), "spacing": s.apart,
               "partition": s.use}
        if s.lines is not None:
            low, high = floor.z[s.host]
            z = high - s.deep if s.face == "high" else low + s.deep
            up = [z + v * (1 if s.face == "low" else -1) for v in s.legs]
            out.append({**row, "layout": "drawn", "bars": drawn(s.host, [
                [*[(*p, up[0])] * bool(s.legs[0]), (*p, z), (*q, z),
                 *[(*q, up[1])] * bool(s.legs[1])] for p, q in s.lines])})
            continue
        ends = s.bars()
        long = int((np.hypot(*(ends[:, 1] - ends[:, 0]).T) + sum(s.legs)
                    > stock).sum()) if len(ends) else 0
        if long:
            f = by[s.host]
            good = s.face == "low" or slabs.top_bond(f.h)
            # Every other bar in a section: one more than half of an odd
            # number of them.
            row["lap"] = math.ceil(code.tension_lap(code.basic_anchorage(
                f.concrete, s.steel, s.d, good), s.d, math.ceil(
                    long / 2) / long) * 100) / 100
            # What is bent is of the bar too.
            row["most"] = stock - 2 * max(s.legs)
        out.append({**row, "layout": "slab_top" if s.face == "high"
                    else "slab_bottom", "angle": round(s.turn, 4),
                    "past_edge": True, "edge_hook": s.leg, **(
                        {} if s.leg_far is None else {
                            "edge_hook_far": s.leg_far}), "region": [
                        [round(float(v), 4) for v in p] for p in
                        s.region.exterior.coords[:-1]]})
    for s in d.drawn:
        out.append({"host": s.host, "layout": "drawn", "type": types[
            s.steel, s.d], "spacing": s.apart, "partition": s.use,
            "bars": drawn(s.host, s.lines)})
    return out


def read_back(floor: Floor, sets: dict) -> tuple:
    """``(mats, rings)`` of the bars the model has in the slabs of a storey:
    ``sets`` are the sets of bars by the number of their piece."""
    from core.rebar_check import layout_of
    out: list[Mat] = []
    studs: dict = {}
    by = {f.piece: f for f in floor.fields}
    for n in floor.pieces:
        for s in sets.get(n, ()):
            what, own = layout_of(s), s.set["layout"]
            use = s.set.get("partition") or ""
            flat = [b.points - np.outer([by[n].rise(*p[:2]) for p
                                         in b.points], (0, 0, 1))
                    for b in s.bars]
            if what == "SlabStraight":
                kept = own[what]
                rows = [_run(v) for v in flat]
                if rows:
                    out.append(Mat(
                        kept["top"], s.diameter, s.grade, kept["spacing"],
                        np.array([r[0] for r in rows]), float(np.mean(
                            [r[1] for r in rows])), _hooks(kept) if (
                            s.set.get("placement") or {}).get("past_edge")
                        else rows[0][2], n))
            elif what == "Drawn" and use == "ring":
                studs.setdefault((s.diameter, s.grade), []).extend(
                    v[1] for v in flat)
            elif what == "Drawn" and use == "edge":
                out += mats(floor, (), [Drawn(
                    s.grade, s.diameter, flat, n, "edge",
                    own[what]["spacing"])])
            elif what == "Drawn" and use == "joist":
                rows = [_run(v) for v in flat]
                z = float(np.mean([r[1] for r in rows]))
                low, high = floor.z[n]
                out.append(Mat(
                    z > (low + high) / 2, s.diameter, s.grade,
                    own[what]["spacing"], np.array([r[0] for r in rows]), z,
                    rows[0][2], n))
    return out, _rings_of(floor, studs)


# ---- changed by hand -------------------------------------------------------------------------------------------

def sheets_in(floor: Floor, sets: dict) -> list[Sheet]:
    """The meshes and the bars of the joists the model has, as they can be
    changed: what closes edges and goes round columns is made again from
    them."""
    from core.rebar_check import layout_of
    out = []
    by: dict = {}
    for f in floor.fields:
        by.setdefault(f.piece, []).append(f)
    for n in floor.pieces:
        x, y = floor.origins.get(n, (0.0, 0.0))
        low, high = floor.z[n]
        for s in sets.get(n, ()):
            what, use = layout_of(s), s.set.get("partition") or "mesh"
            if what == "SlabStraight":
                own = s.set["layout"][what]
                ring = (s.set.get("placement") or {}).get("region")
                region = Polygon([(a + x, b + y) for a, b in ring]) if ring \
                    else by[n][0].area
                sheet = Sheet("high" if own["top"] else "low", s.grade,
                              s.diameter, own["spacing"], own["angle_deg"]
                              % 180, region, s.set["cover"] + s.diameter / 2,
                              n, use, _hooks(own)[0], leg_far=_hooks(own)[1]
                              if own.get("hook_far") is not None else None)
            elif what == "Drawn" and use == "joist":
                rows = [_run(b.points) for b in s.bars]
                z = float(np.mean([r[1] for r in rows]))
                top = z > (low + high) / 2
                lines = np.array([r[0] for r in rows])
                turn = math.degrees(math.atan2(*(lines[0, 1] - lines[0, 0])[
                    ::-1])) % 180
                region = shapely.MultiPoint(lines.reshape(-1, 2)).convex_hull
                sheet = Sheet("high" if top else "low", s.grade, s.diameter,
                              s.set["layout"][what]["spacing"], turn, region,
                              high - z if top else z - low, n, use,
                              rows[0][2][0], lines=lines, leg_far=rows[0][
                                  2][1] if rows[0][2][0] != rows[0][2][1]
                              else None)
            else:
                continue
            middle = sheet.region.centroid
            sheet.panel = min(by[n], key=lambda f: f.area.distance(
                middle)).name
            out.append(sheet)
    return out


def completed(floor: Floor, sheets, criteria, rings=None) -> Design:
    """The bars of a floor with those meshes: its edges closed, its columns
    held against punching — by ``rings`` when given —, and all of it held
    against the forces."""
    sheets = list(sheets)
    left: list = []
    if rings is None:
        rings, left = _ringed(floor, sheets, criteria)
    d = Design(sheets, [*_trimmed(floor, sheets), *_studs(floor, rings)],
               rings, None, list(left))
    judge(floor, d)
    return d


def based(floor: Floor, sheets, criteria, face: str, bars: tuple,
          panels=None) -> list[Sheet]:
    """The meshes with a base of the user's: ``bars`` as ``(steel, size,
    apart along, apart across)`` all over the ``panels`` (names; None: all),
    and more only where it is not enough."""
    steel, d, *apart = bars
    kinds = criteria.bars("slab_bottom" if face == "low" else "slab_top")
    kinds = sorted({*kinds, (steel, d)}, key=lambda b: b[1])
    chosen = [f for f in floor.fields if not f.joists and not f.why
              and (panels is None or f.name in panels)]
    names = {f.name for f in chosen}
    out = [s for s in sheets if not (s.panel in names and s.face == face
                                     and s.use in ("mesh", "more"))]
    for f in chosen:
        old = next((s for s in sheets if s.panel == f.name and s.use
                    == "mesh" and s.face == face), None)
        region = old.region if old is not None else _reach(
            floor, f, slabs.PAST)
        for k, turn in enumerate((f.turn, f.turn + 90)):
            deep = f.cover[face == "high"] + d * (k + .5)
            base = Sheet(face, steel, d, apart[k], turn % 180, region, deep,
                         f.piece, "mesh", old.leg if old else 0.0, f.name)
            out.append(base)
            out += _extras(f, turn, _need(f, turn, face == "high", f.h
                                          - deep), base, kinds) or []
    return out


def filled(floor: Floor, sheets, criteria) -> list[Sheet]:
    """The meshes with more bars where those there are not enough."""
    d = Design(list(sheets))
    _mended(floor, d, {True: criteria.bars("slab_top"), False: criteria.bars(
        "slab_bottom")})
    return d.sheets


def resized(floor: Floor, s: Sheet, along: tuple, across: tuple
            ) -> Sheet | None:
    """Those bars from and to other places, along them and across them, no
    farther than there is concrete to cover them; None when nothing is left.
    What it had of a shape of its own goes on with its sides."""
    if s.lines is not None:
        return None
    whole = s.region
    for way, now, then in zip(s.ways, s.spans(), (along, across)):
        for k, sign in ((0, -1), (1, 1)):
            more = (then[k] - now[k]) * sign
            if more > 1e-6:
                go = way * more * sign
                at = np.array(whole.exterior.coords)[:, :2]
                whole = unary_union([whole, Polygon(at + go), *[
                    Polygon([p, q, q + go, p + go]).buffer(0)
                    for p, q in zip(at, at[1:])]])
    # Into a slab beside it only where the face is as high.
    face = s.face == "high"
    solid = unary_union([s.region, *[
        f.area.buffer(1e-3) for f in floor.fields if f.piece == s.host
        or abs(floor.z[f.piece][face] - floor.z[s.host][face]) < 5e-3], *[
            h.plan for h in floor.holders]]).intersection(unary_union([
                floor.whole.buffer(1e-3), *[h.plan for h in floor.holders]]))
    cover = max(next(f for f in floor.fields if f.piece == s.host).cover)
    got = [g for g in shapely.get_parts(whole.intersection(_rect(
        s.turn, along, across)).intersection(solid.buffer(
            -cover - 1e-3, join_style="mitre")).buffer(
                -.05, join_style="mitre").buffer(.05, join_style="mitre")) if g.geom_type == "Polygon"]
    if not got:
        return None
    region = Polygon(max(got, key=lambda g: g.area).exterior).simplify(.002)
    return replace(s, region=region) if region.area > .01 else None


def parted(s: Sheet) -> tuple | None:
    """Two bands of those bars, side by side, each to be changed by itself;
    of an outline a band cuts in pieces, each of them."""
    along, (low, high) = s.spans()
    half = math.ceil((high - low) / s.apart - 1e-6) // 2 * s.apart
    if s.lines is not None or half < s.apart - 1e-6:
        return None
    bands = []
    for band in ((low, low + half), (low + half, high)):
        cut = s.region.intersection(_rect(s.turn, along, band))
        bands += [replace(s, region=Polygon(part.exterior))
                  for part in shapely.get_parts(cut) if part.area > .005]
    return tuple(bands)


def _alike(a: Sheet, b: Sheet) -> bool:
    """Whether two lots of bars run the same way in the same face of a
    slab."""
    return a.lines is None and b.lines is None and (a.face, a.host) == (
        b.face, b.host) and abs((a.turn - b.turn + 90) % 180 - 90) < .1


def beside(sheets, k: int) -> int | None:
    """The bars that touch those of ``k`` and could be one with them."""
    a = sheets[k]
    near = [(a.region.centroid.distance(b.region.centroid), j)
            for j, b in enumerate(sheets) if j != k and _alike(a, b)
            and b.use == a.use and j != mate(sheets, k)
            and a.region.distance(b.region) < .02]
    return min(near)[1] if near else None


def joined(sheets, k: int) -> list[Sheet]:
    """Those of ``k`` and the ones beside them as one, with the heavier of
    the two."""
    j = beside(sheets, k)
    if j is None:
        return list(sheets)
    a, b = sheets[k], sheets[j]
    best = max(a, b, key=lambda s: s.area * _strong(s.steel))
    whole = unary_union([a.region.buffer(.011, join_style="mitre"),
                         b.region.buffer(.011, join_style="mitre")]).buffer(
                             -.011, join_style="mitre")
    one = replace(best, region=Polygon(whole.exterior).simplify(.002),
                  panel=a.panel)
    return [one if i == k else s for i, s in enumerate(sheets) if i != j]


def mate(sheets, k: int) -> int | None:
    """The bars of another size that go between those of ``k``."""
    a = sheets[k]
    for j, b in enumerate(sheets):
        if j == k or not _alike(a, b) or b.use != a.use or abs(
                a.apart - b.apart) > 1e-4:
            continue
        (al, ac), (bl, bc) = a.spans(), b.spans()
        ends = [abs(p - q) for p, q in zip(al, bl)]
        sides = [abs(abs(p - q) - a.apart / 2) for p, q in zip(ac, bc)]
        if max(*ends, *sides) < .02 and (ac[1] - ac[0] - bc[1] + bc[0]
                                         ) != 0:
            return j
    return None


def mixed(s: Sheet, other: tuple) -> tuple | None:
    """Those bars with one of another size in the place of every second:
    ``(the ones that stay, those of the other)``; None when they are too few
    or their outline would not stay whole."""
    along, (low, high) = s.spans()
    if s.lines is not None or high - low < 2 * s.apart + .05:
        return None
    steel, d = other
    inner = s.region.intersection(_rect(s.turn, along, (
        low + s.apart, high - s.apart)))
    part, *more = [g for g in shapely.get_parts(inner) if g.area > .005]
    if more:
        return None
    return replace(s, apart=2 * s.apart), replace(
        s, steel=steel, d=d, apart=2 * s.apart, deep=s.deep + (d - s.d) / 2,
        region=Polygon(part.exterior))


def alone(sheets, k: int) -> tuple:
    """``(sheets, k)`` with the bars of ``k`` and their mates as one size
    again, that of the outer ones."""
    j = mate(sheets, k)
    if j is None:
        return list(sheets), k
    out, inner = (k, j) if sheets[k].region.area > sheets[j].region.area \
        else (j, k)
    one = replace(sheets[out], apart=sheets[out].apart / 2)
    left = [one if i == out else s for i, s in enumerate(sheets)
            if i != inner]
    return left, out - (inner < out)


def _hooks(kept: dict) -> tuple:
    """The legs at the two ends, as the engine keeps them."""
    far = kept.get("hook_far")
    return abs(kept["hook"]), abs(kept["hook"] if far is None else far)


def _run(points: np.ndarray) -> tuple:
    """The longest straight part of a bar in plan, how high it is and the
    bends at its ends."""
    way = np.hypot(*np.diff(points[:, :2], axis=0).T)
    k = int(way.argmax())
    legs = tuple(float(np.linalg.norm(np.diff(part, axis=0), axis=1).sum())
                 if len(part) > 1 else 0.0
                 for part in (points[:k + 1], points[k + 1:]))
    return points[[k, k + 1], :2], float(points[k, 2]), legs


def _rings_of(floor: Floor, studs: dict) -> dict:
    """The bars against punching about each column, ring by ring."""
    out = {}
    for (d, steel), feet in studs.items():
        at = np.array(feet)[:, :2]
        near = np.array([shapely.distance(shapely.points(at), p.plan)
                         for p in floor.posts])
        for k, post in enumerate(floor.posts):
            mine = np.sort(near[k][near.argmin(0) == k])
            if not len(mine):
                continue
            cuts = np.flatnonzero(np.diff(mine) > .03) + 1
            groups = np.split(mine, cuts)
            apart = float(np.mean(np.diff([g.mean() for g in groups]))) \
                if len(groups) > 1 else slab_strength.RING * .1
            out[post.name] = Rings(d, steel, len(groups), min(map(
                len, groups)), apart)
    return out


def words(verdict: Verdict | None, on) -> str:
    """The bars of a storey in a few words: the mesh of its panels."""
    if verdict is None or not on:
        return ""
    sizes: dict = {}
    for m in on:
        sizes.setdefault(m.top, set()).add(round(m.d * 1000, 1))
    parts = []
    for top, name in ((False, tr("bottom")), (True, tr("top"))):
        if top in sizes:
            parts.append(name + " ø " + " · ".join(
                localized(f"{d:g}") for d in sorted(sizes[top])))
    return "; ".join(parts)
