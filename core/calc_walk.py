"""Who walks on a floor of steel beams (NBR 8800, Annex I): how fast each bay
of it moves and how much, by the simplified way of I.2. Geometry out of the
structure of :mod:`core.calc_model`; units: kN, m, t.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from core import nbr6120
from core.calc_checks import FAIL, PASS, UNVERIFIED, Check
from core.composite_strength import E_MOVES, Floor, with_slab
from core.i18n import tr
from core.steel_strength import E
from core.units import localized

NAME = "Moves under who walks on it"
G = 9.81
#: From how slow to how fast the simplified way is good, Hz (I.2.1).
SLOW, FAST = 3.0, 9.0
#: By the place of NBR 6120: the acceleration let, m/s² (Table I.3), what the
#: use damps (Table I.2) and the part of its load that is there (I.1.5).
OFFICE, SHOP, WAY, MALL = ((.050, .010, .1), (.050, .010, .1),
                           (.150, .005, 0.0), (.150, 0.0, 0.0))
LET = {"home": OFFICE, "hotel": OFFICE, "office": OFFICE, "bank": OFFICE,
       "school": OFFICE, "library": OFFICE, "shop": SHOP, "market": SHOP,
       "hospital": (.025, .010, .1), "garage": WAY, "stairs": WAY,
       "hall": OFFICE, "hall.mall": MALL, "hall.public": MALL,
       "station.station": MALL, "station.airport": MALL,
       "hospital.surgery": (.006, .010, .1), "hospital.lab": (.006, .010,
                                                              .1)}
#: Where people move together: only a dynamic analysis tells (I.1.3).
RHYTHM = {"gym", "court", "dance", "sports", "party", "movable",
          "stage"}
#: Nobody walks there but for upkeep.
UPKEEP = {"home.ceiling", "home.attic", "roof.upkeep", "roof.solar",
          "garden.closed"}
#: Of the structure alone (Table I.2).
DAMPING = .010


@dataclass
class Bay:
    """A span of a beam as the floor sees it: once alone, or once with each
    of the beams that carry it."""

    piece: int
    floors: list = field(default_factory=list)
    #: The pieces that carry it, one of each floor.
    under: tuple = ()
    #: The acceleration that is let, and why it is not looked at.
    let: float = 0.0
    why: str = ""
    #: The slab that moves with it and with those under it, m: how thick and
    #: how wide.
    thick: float = 0.0
    wide: float = 0.0
    wides: tuple = ()

    @property
    def worst(self) -> tuple:
        """``(floor, frequency, acceleration)``."""
        return max(((f, *f.walked()) for f in self.floors),
                   key=lambda r: (r[1] < SLOW, r[1] <= FAST, r[2]))

    def with_(self, profiles: dict) -> "Bay":
        """The same with other profiles, by piece."""
        new = [replace(f, ib=with_slab(profiles[self.piece], self.wide,
                                       self.thick))
               if self.piece in profiles else f for f in self.floors]
        for k, n in enumerate(self.under):
            if n in profiles:
                new[k] = replace(new[k], ip=with_slab(
                    profiles[n], self.wides[k], self.thick))
        return replace(self, floors=new)


def good(bay: Bay) -> bool:
    """Whether it does, or it is not looked at."""
    if not bay.floors:
        return True
    _f, fast, most = bay.worst
    return fast > FAST or fast >= SLOW and most <= bay.let * 1.0005


def rule(use: str) -> tuple | str | None:
    """What Annex I asks of a use; a text when it has no rule for it; None
    when nobody walks there."""
    place, _dot, key = use.partition(".")
    if use in UPKEEP:
        return None
    if key in RHYTHM or place == "stand":
        return tr("people move together there: by a dynamic analysis (I.3)")
    return LET.get(use) or LET.get(place) or tr(
        "Table I.3 has no limit for this use")


def _reach(area, at, way) -> float:
    """How far the floor goes from a point, one way."""
    far = np.asarray(at) + np.asarray(way) * 200.0
    cut = LineString((at, far)).intersection(area)
    parts = [g for g in getattr(cut, "geoms", [cut]) if g.length > 0]
    return next((g.length for g in parts
                 if g.distance(Point(at)) < .15), 0.0)


def _next(lines, at, way, most: float) -> float:
    """How far the next beam or wall along ``way`` is, up to ``most``."""
    far = np.asarray(at) + np.asarray(way) * most
    ray = LineString((np.asarray(at) + np.asarray(way) * .10, far))
    best = most
    for g in lines:
        (ax, ay), (bx, by) = g.coords[0], g.coords[-1]
        long = math.hypot(bx - ax, by - ay)
        if long < .10 or abs((bx - ax) * way[0] + (by - ay) * way[1]) > \
                .35 * long:                # not across the way
            continue
        hit = ray.intersection(g)
        if not hit.is_empty:
            best = min(best, hit.distance(Point(at)))
    return best


def bays(s, members, damps: float = 0.0) -> None:
    """The bays of each beam of steel that carries a floor, on its member.
    ``damps``: what ceilings and partitions add (Table I.2)."""
    lines = {line.name: line for line in s.lines}
    plan = {}
    for line in s.lines:
        if line.storey == "bars":
            continue
        for i, j in zip(line.nodes, line.nodes[1:]):
            a, b = s.nodes[i][:2], s.nodes[j][:2]
            if math.dist(a, b) > .02:
                plan.setdefault(line.storey, []).append((line.name,
                                                         LineString((a, b))))
    posts = [np.array(s.nodes[n]) for stack in s.stacks
             for b in s.bars.values() if b.piece in stack.pieces
             for n in (b.i, b.j)]
    of = {m.name: m for m in members if m.kind == "beam"}
    spans = {}
    for m in of.values():
        line = lines[m.name]
        at = [0.0]
        for i, j in zip(line.nodes, line.nodes[1:]):
            at.append(at[-1] + math.dist(s.nodes[i], s.nodes[j]))
        pts = np.array([s.nodes[n] for n in line.nodes])
        spans[m.name] = [(a, b, both, *(np.array([np.interp(
            x, at, pts[:, k]) for k in range(3)]) for x in (a, b)))
            for a, b, both in m.of.spans]

    def on_post(p) -> bool:
        return any(math.dist(p[:2], q[:2]) < .15 and abs(p[2] - q[2]) < .60
                   for q in posts)

    def carrier(m, p):
        """The span of another beam of steel that a point stands on."""
        if on_post(p):
            return None
        for name, rows in spans.items():
            if name == m.name or of[name].storey != m.storey:
                continue
            for row in rows:
                a, b, both, u, v = row
                way = LineString((u[:2], v[:2]))
                if both and way.distance(Point(p[:2])) < .15 and min(
                        math.dist(p[:2], u[:2]), math.dist(
                            p[:2], v[:2])) > .30:
                    return of[name], row
        return None
    under = {name: [(carrier(of[name], r[3]), carrier(of[name], r[4]))
                    for r in rows] for name, rows in spans.items()}
    carries = {(got[0].name, got[1][0]) for rows in under.values()
               for pair in rows for got in pair if got}
    for name, rows in spans.items():
        m = of[name]
        m.bays = []
        panels = [p for p in s.panels if p.storey == m.storey]
        if not panels:
            continue
        floor = unary_union([p.area.buffer(.02) for p in panels])
        solid = [g for _n, g in plan.get(m.storey, ())] + [
            LineString(w.path) for w in getattr(s.read, "shells", ())
            if len(w.path) > 1 and min(abs(w.z[0] - rows[0][3][2]), abs(
                w.z[1] - rows[0][3][2])) < .6]
        for row, pair in zip(rows, under[name]):
            a, b, both, u, v = row
            if (name, a) in carries:
                continue                   # told of with what it carries
            got = _bay(m, a, b, both, u, v, pair, panels, floor, solid, s,
                       DAMPING + damps)
            if got is not None:
                m.bays.append(got)


def _profile(m, x: float):
    part = next((p for p in m.parts if p.a - 1e-6 <= x <= p.b + 1e-6), None)
    return part.piece if part else m.pieces[0], part.profile if part else None


def _bay(m, a, b, both, u, v, pair, panels, floor, solid, s,
         damping) -> Bay | None:
    piece, profile = _profile(m, (a + b) / 2)
    lb = b - a
    if lb < 1.0 or profile is None or profile.shape != "i":
        return None
    middle = ((u + v) / 2)[:2]
    along = (v - u)[:2] / max(math.dist(u[:2], v[:2]), 1e-9)
    side = np.array((-along[1], along[0]))
    far = [_reach(floor, middle + k * side * .05, k * side) for k in (1, -1)]
    gaps = [_next(solid, middle, k * side, f) if f > .30 else 0.0
            for k, f in zip((1, -1), far)]
    if max(gaps) == 0.0:
        return None                        # no floor on it
    over = [p for p in panels if any(p.area.buffer(.05).contains(Point(
        middle + k * side * min(.40, g / 2))) for k, g in zip((1, -1), gaps)
        if g)]
    uses = sorted({w for p in over for w in s.uses.get(p.id, ())})
    rules = {w: rule(w) for w in uses}
    if not uses or all(r is None for r in rules.values()):
        return None
    why = next((r for r in rules.values() if isinstance(r, str)), "")
    if not both:
        why = why or tr("an overhang: by a dynamic analysis (I.3)")
    if why:
        return Bay(piece, why=why)
    let, damp, part = min((r for r in rules.values() if r), key=lambda r: (
        r[0], r[1]))
    thick = min(p.slab.weight / nbr6120.CONCRETE for p in over)
    load = min(p.slab.weight + p.slab.laid for p in over) + part * min(
        nbr6120.USES[w].q for w in uses)
    edge = min(gaps) < .30
    wide = sum(gaps) / 2
    m_ = load / G + profile.a * nbr6120.STEEL / G / wide
    goes = min(lb / (8 if edge else 4), wide)
    ib = with_slab(profile, goes, thick)
    seen = Floor(m_, lb, wide, ib, thick ** 3 / 12 * E_MOVES / E,
                 bays=(sum(far) / wide, 1), edge=edge,
                 damping=damping + damp)
    below = [got for got in pair if got]
    pieces, ways, wides = [], [], []
    ends = [_reach(floor, middle + k * along * .05, k * along)
            for k in (-1, 1)]
    for mate, (c, d, *_r) in below:
        one, p = _profile(mate, (c + d) / 2)
        if p is None or p.shape != "i":
            return Bay(piece, why=tr(
                "the beam under it has a shape that is not read"))
        pieces.append(one)
        # What of the floor lies past it.
        past = ends[0 if mate is (pair[0] or (None,))[0] else 1] - lb / 2
        last = past < .30
        long = d - c
        wides.append(min(long / (8 if last else 4), lb))
        ways.append(replace(
            seen, lp=long, n=max(round(long / wide), 1), last=last,
            part=.5 if last else 1.0, ip=with_slab(p, wides[-1], thick),
            bays=(sum(far) / long, sum(ends) / lb)))
    return Bay(piece, ways or [seen], tuple(pieces), let, "", thick, goes,
               tuple(wides))


def check(bay: Bay) -> Check:
    if not bay.floors:
        return Check(NAME, "NBR 8800, Annex I", UNVERIFIED, unit="",
                     note=bay.why)
    floor, f, most = bay.worst
    said = tr("f0 = {f} Hz; mass {m} kg/m², damping {d} %",
              f=localized(f"{f:.1f}"), m=round(floor.m * 1000),
              d=localized(f"{100 * floor.damping:.1f}"))
    if f < SLOW:
        return Check(NAME, "NBR 8800, I.1.6", UNVERIFIED, f, SLOW,
                     unit="Hz", how=said,
                     note=tr("under 3 Hz it moves with the step: make it "
                             "stiffer, or a dynamic analysis tells (I.3)"))
    if f > FAST and most > bay.let * 1.0005:
        return Check(NAME, "NBR 8800, I.2.1", UNVERIFIED, unit="", how=said,
                     note=tr("over 9 Hz the simplified way does not go: a "
                             "dynamic analysis tells (I.3)"))
    return Check(NAME, "NBR 8800, I.2.4", PASS if most <= bay.let * 1.0005
                 else FAIL, most, bay.let, False, "m/s²",
                 used=most / bay.let, how=said, note=tr(
                     "over 9 Hz, past what I.2 goes to: taken as at 9 Hz")
                 if f > FAST else "")
