# SPDX-License-Identifier: GPL-3.0-or-later
"""The strength of the beams of concrete (NBR 6118:2023, Amendment 1 of 2026):
a line of beams read as one, from support to support, the steel its forces ask
for all along it, and what the bars it has are worth against that — bending,
shear, torsion, the bars where they end, the steel that hangs another beam,
sag, cracks, vibration and a thin beam that turns over.

:func:`run_of` puts together a line, its forces (:mod:`core.calc_answer`) and
its pieces (:mod:`core.bim_members`); :func:`verify` holds bars against it,
those in the model or those :mod:`core.calc_beam_bars` proposes. kN, m; along
the line, from its first node."""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np
from shapely.geometry import LineString, MultiLineString, Point

from core import calc_criteria, calc_fire
from core import concrete_strength as cs
from core import nbr6118 as code
from core.bim_members import Beam
from core.calc_answer import MY, MZ, N, T, VZ, Answer
from core.calc_checks import FAIL, PASS, UNVERIFIED, Check, Judged, compared
from core.i18n import tr
from core.units import localized

#: How far apart the places are at which a beam is looked at, m.
STEP = .05
#: Two ends nearer than this are one.
SAME = 2e-3
#: The pin, in diameters, of a bar bent in the corner of a frame that pulls
#: all it takes, by its steel (NBR 6118, 18.2.2).
CURVED = {"CA-25": 10, "CA-50": 15, "CA-60": 18}
#: The sags allowed, over the span (Table 13.3): seen; of the load of use;
#: after the walls are up, with its most in metres; and the camber.
SEEN, FELT, WALLS, WALLS_MOST, CAMBER = 250, 350, 500, .010, 350
#: How steady a floor has to be, Hz (Table 23.1, the higher of the two of the
#: offices), and never under the last (23.3, Amendment 1).
STEADY = {"office": 4.0, "gym": 8.0, "dance": 7.0, "seats": 3.5}
LEAST_STEADY = 3.0


#: The uses of NBR 6120 (its keys) that are of each kind of it.
SWUNG = {
    "gym": ("home.gym", "home.court", "school.gym", "school.court",
            "hotel.gym", "club.gym", "club.sports", "club.court",
            "stand.hall"),
    "dance": ("home.party", "school.dance", "school.movable", "hotel.party",
              "hotel.movable", "assembly.movable", "assembly.stage",
              "club.dance", "club.movable", "stand.movable"),
    "seats": ("shop.cinema", "school.fixed", "hotel.fixed",
              "assembly.fixed", "cinema.fixed", "club.fixed",
              "stand.fixed"),
    "office": ("office.room", "office.files", "office.call",
               "office.corridor", "office.common_corridor", "bank.office",
               "bank.board", "bank.branch", "shop.admin", "market.admin",
               "school.admin", "library.admin", "hotel.admin",
               "hospital.admin", "restaurant.admin", "industry.admin",
               "museum.admin", "club.admin", "prison.admin")}
#: A steel this small is of the rounding, m².
NOTHING = 5e-6


class Unfit(Exception):
    """Why the rules here do not serve a beam, said to the user."""


# ---- the line ---------------------------------------------------------------------------

@dataclass
class Hold:
    """What holds the line: where, its two faces, and what it is:
    ``column``, ``beam`` or ``other`` (a column not of concrete)."""

    x: float
    low: float
    high: float
    kind: str
    name: str
    #: The number of the piece.
    piece: int = 0
    #: How far bars at the corners of the beam may go in it, each way: less
    #: than its faces when it is turned.
    within: tuple | None = None


@dataclass
class Stretch:
    """A piece of the line: ``start`` is where its axis begins, ``way`` 1, or
    -1 when it was drawn the other way; ``cos`` that of its slope."""

    member: Beam
    start: float
    way: int
    cos: float

    @property
    def ends(self) -> tuple:
        far = self.start + self.way * self.member.long
        return min(self.start, far), max(self.start, far)

    def x(self, u: float) -> float:
        return self.start + self.way * u

    def u(self, x: float) -> float:
        return (x - self.start) * self.way


@dataclass
class Span:
    #: Between the axes of what holds it, and between their faces.
    a: float
    b: float
    low: float
    high: float
    left: Hold | None
    right: Hold | None
    #: Whether another span goes on past each end.
    goes: tuple = (False, False)

    @property
    def held(self) -> bool:
        return self.left is not None and self.right is not None

    @property
    def middle(self) -> float:
        return (self.low + self.high) / 2


@dataclass
class Rod:
    """A bar along the line: where it stands across it, from where to where,
    and the leg bent at each end."""

    v: float
    z: float
    a: float
    b: float
    legs: tuple
    d: float
    steel: str
    side: bool = False

    @property
    def area(self) -> float:
        return code.area(self.d)


@dataclass
class Hoop:
    """The stirrups at a place of the line."""

    x: float
    d: float
    steel: str
    legs: int
    #: The most from a leg to the next.
    apart: float = 0.0
    #: How they lean, degrees: upright, or the diagonals of a lattice girder,
    #: which do not close round the beam.
    lean: float = 90.0
    #: The angle of the hooks that close them.
    hook: float = 135.0

    @property
    def area(self) -> float:
        return self.legs * code.area(self.d)

    def works(self, cot: float) -> float:
        """The upright steel that takes the same shear (17.4.2.2,
        17.4.2.3)."""
        turn = math.radians(self.lean)
        return self.area * (math.cos(turn) / math.sin(turn) + cot) \
            * math.sin(turn) / cot


@dataclass
class Hung:
    """Another beam that rests on this one: the most it puts on it, kN, and
    the part of it that is hung (18.3.6)."""

    x: float
    name: str
    force: float
    part: float
    combination: str
    under: bool = False
    #: Half of its width.
    half: float = 0.0


@dataclass
class Run:
    """A line of beams ready to be looked at."""

    name: str
    storey: str
    stretches: list
    holds: list
    spans: list
    hung: list
    x: np.ndarray
    #: By place: width, height, and the flange above and under it.
    width: np.ndarray
    height: np.ndarray
    above: tuple
    under: tuple
    #: Ultimate: a row a combination, a column a place.
    n: np.ndarray
    v: np.ndarray
    m: np.ndarray
    t: np.ndarray
    side: np.ndarray
    names: list
    #: In service, by kind: the moments, and the names of the combinations.
    service: dict
    #: The moments of the own weight alone, and those of the load of use.
    own: np.ndarray
    use: np.ndarray
    concrete: code.Concrete
    cover: float
    exposure: int
    aggregate: float
    hook: float
    #: What the user chose for the design (:data:`core.calc_criteria`).
    how: dict
    notes: list = field(default_factory=list)
    #: The uses of the floor it holds that ask for a steady one; None when
    #: it holds no floor.
    steady: tuple | None = None
    #: Whether a slab holds it sideways, by place.
    braced: np.ndarray | None = None
    #: What comes down on it at one place, by combination: ``(where,
    #: forces)``.
    points: list = field(default_factory=list)
    #: The axial force in service, by kind.
    pull: dict = field(default_factory=dict)
    #: The shear of all that is permanent.
    dead: np.ndarray | None = None
    #: The part of the moments over the supports that is kept (14.6.4.3).
    kept: float = 1.0
    #: Whether a wall holds it all along.
    wall: bool = False
    #: The ledge at its bottom, with what is on it (:mod:`core.ledge`).
    ledge: object = None
    #: In a fire (:mod:`core.calc_fire`): what each piece has to stand.
    fires: dict = field(default_factory=dict)
    #: The combinations without wind, which it is taken from.
    calm: np.ndarray | None = None
    #: What its bars keep to over the code (:data:`core.calc_criteria`).
    #: Its ends that are corbels, ``(where, words)``.
    corbels: list = field(default_factory=list)
    #: Whether all of the use on it is that of homes (Table 11.2).
    homes: bool = False
    #: Where a column stands on it or holds it.
    posts: tuple = ()
    rules: dict = field(default_factory=lambda: dict(
        calc_criteria.SUGGESTED["beam"]))

    def __post_init__(self) -> None:
        if self.braced is None:
            self.braced = self.above[1] > 0

    def stretch(self, x: float) -> Stretch:
        return min(self.stretches, key=lambda s: max(
            s.ends[0] - x, x - s.ends[1], 0.0))

    def at(self, x: float) -> int:
        k = int(self.x.searchsorted(x))
        if k <= 0:
            return 0
        if k >= len(self.x):
            return len(self.x) - 1
        return k if self.x[k] - x < x - self.x[k - 1] else k - 1

    def fewer(self) -> Run:
        """The line with only the combinations that are the most of some
        force somewhere: enough to choose bars by, not to verify them."""
        rows: set = set()
        for f in (self.m, self.v, self.n):
            rows |= {*f.argmax(0).tolist(), *f.argmin(0).tolist()}
        rows |= set(np.abs(self.t).argmax(0).tolist())
        rows = sorted(rows)
        out = replace(self, n=self.n[rows], v=self.v[rows], m=self.m[rows],
                      t=self.t[rows], side=self.side[rows],
                      names=[self.names[k] for k in rows],
                      points=[(x, p[rows]) for x, p in self.points],
                      calm=None if self.calm is None else self.calm[rows])
        return out

    @property
    def length(self) -> float:
        return float(self.x[-1])


def _fine(of) -> tuple:
    """Places near enough along the line, and of each: the bar it is of and
    how to read it from the places of the analysis."""
    out, start = [], 0
    names = list(of.bar)
    while start < len(names):
        stop = start
        while stop < len(names) and names[stop] == names[start]:
            stop += 1
        x = of.x[start:stop]
        long = x[-1] - x[0]
        if long > 1e-6:
            n = max(int(math.ceil(long / STEP)), 2)
            out.append((slice(start, stop), np.linspace(x[0], x[-1], n + 1)))
        start = stop
    return out, np.concatenate([g for _s, g in out])


def _read(of, rows, cuts) -> np.ndarray:
    """The forces of the combinations ``rows`` at the places of ``cuts``: the
    moment by its slope, which is the shear."""
    all_ = np.tensordot(rows, of.v, 1)
    parts = []
    for cut, grid in cuts:
        x, f = of.x[cut], all_[:, cut]
        j = np.clip(np.searchsorted(x, grid, "right") - 1, 0, len(x) - 2)
        h = x[j + 1] - x[j]
        t = np.where(h > 1e-9, (grid - x[j]) / np.maximum(h, 1e-9), 0.0)
        got = f[:, j] * (1 - t)[None, :, None] + f[:, j + 1] * t[
            None, :, None]
        a, b = f[:, j, MY], f[:, j + 1, MY]
        # What its two ends and the two shears say of the bend between them.
        c = (f[:, j, VZ] - f[:, j + 1, VZ]) * h / 2
        got[:, :, MY] = a * (1 - t) + b * t + c * t * (1 - t)
        parts.append(got)
    return np.concatenate(parts, 1)


def _holds(s, line, of, spots) -> list[Hold]:
    """What holds the line, with its faces along it."""
    stub: dict = {}
    for m in s.model["members"]:
        if m["kind"] == "stub":
            stub.setdefault(m["i"], set()).add(m["j"])
            stub.setdefault(m["j"], set()).add(m["i"])
    columns = {c.id: c for c in s.read.columns}
    at_node: dict = {}
    for b in s.bars.values():
        if b.kind == "column":
            for n in (b.i, b.j):
                at_node.setdefault(n, []).append(b)
    out = []
    for x, name in of.marks:
        node, way = min(spots, key=lambda p: abs(p[0] - x))[1:]
        here = np.array(s.nodes[node][:2])
        found = [b for n in (node, *stub.get(node, ())) for b in at_node.get(
            n, ())]
        if found:
            c = columns[found[0].piece]
            cut = _through(c.outline(), here, way)
            wide = next(s.bars[b].width for b in line.bars
                        if node in (s.bars[b].i, s.bars[b].j))
            beside = np.array((-way[1], way[0])) * max(wide / 2 - .03, .01)
            sides = [_through(c.outline(), here + k * beside, way)
                     for k in (-1, 1)]
            out.append(Hold(x, x + cut[0], x + cut[1], "other"
                            if found[0].section.steel else "column", name,
                            c.id, (x + max(q[0] for q in sides),
                                   x + min(q[1] for q in sides))))
            continue
        other = next((o for o in s.lines if o.name == name
                      and o.storey == line.storey and node in o.nodes), None)
        if other is None:
            out.append(Hold(x, x - .05, x + .05, "beam", name))
            continue
        bar = next(s.bars[b] for b in other.bars if node in (
            s.bars[b].i, s.bars[b].j))
        turn = np.subtract(bar.b, bar.a)
        turn = turn / np.hypot(*turn)
        half = bar.width / 2 / max(abs(way[0] * turn[1] - way[1] * turn[0]),
                                   .2)
        out.append(Hold(x, x - half, x + half, "other" if bar.section.steel
                        else "beam", name, bar.piece))
    return out


def _through(outline, at, way) -> tuple:
    """How far a line through ``at`` goes in an outline, each way."""
    p, q = at - way * 5, at + way * 5
    cut = LineString([p, q]).intersection(outline.buffer(1e-6))
    if cut.is_empty:
        return -.05, .05
    along = [float((np.array(c) - at) @ way) for g in getattr(
        cut, "geoms", (cut,)) for c in g.coords]
    return min(along), max(along)


def run_of(s, a: Answer, line, members, criteria) -> Run:
    """The line ready to be looked at, or :class:`Unfit`."""
    of = a.line(line)
    if of.steel:
        raise Unfit(tr("a beam of steel: its strength comes with the "
                       "calculation of steel"))
    pieces = [members.all.get(n) for n in line.pieces]
    for n, m in zip(line.pieces, pieces):
        if not isinstance(m, Beam):
            raise Unfit(tr("[{n}] is not a beam of concrete", n=n))
        if m.why:
            raise Unfit(m.why)
    margin = float(criteria["margin"]["beam"]) / criteria["target"]
    # The weakest of its pieces: the bars go on from one into the other.
    concrete = min((criteria.concrete("beam", m.id) for m in pieces),
                   key=lambda c: c.grade)
    # Where each piece begins along the line, and each node is.
    stretches, spots, at = {}, [], 0.0
    for name, node, after in zip(line.bars, line.nodes, line.nodes[1:]):
        b = s.bars[name]
        long = math.dist(s.nodes[node], s.nodes[after])
        way = np.subtract(s.nodes[after], s.nodes[node])[:2]
        way = way / max(np.hypot(*way), 1e-9)
        spots += [(at, node, way), (at + long, after, way)]
        if b.piece not in stretches:
            m = members.all[b.piece]
            ahead = b.i == node
            u = b.span[0 if ahead else 1] * m.long / m.length
            stretches[b.piece] = Stretch(m, at - (u if ahead else -u),
                                         1 if ahead else -1,
                                         m.length / m.long)
        at += long
    stretches = list(stretches.values())
    cuts, x = _fine(of)
    names, rows = a.combos("ultimate")
    f = _read(of, rows, cuts) * margin
    f[:, :, MY] = _amplified(f[:, :, MY], criteria["beam"])
    if set(line.nodes) <= s.propped:
        return _on_wall(a, line, of, stretches, cuts, x, f, names,
                        concrete, criteria, pieces, margin)
    holds = _holds(s, line, of, spots)
    # The line may go on past its last node, up to where it is drawn.
    ends = (min(k.ends[0] for k in stretches), max(k.ends[1] for k in
                                                  stretches))
    spans = []
    for p, q, _both in of.spans:
        left, right = (min((h for h in holds), key=lambda h: abs(h.x - w),
                           default=None) for w in (p, q))
        left = left if left and abs(left.x - p) < .06 else None
        right = right if right and abs(right.x - q) < .06 else None
        if left is None and right is None:
            raise Unfit(tr("nothing holds it"))
        spans.append(Span(p, q, left.high if left else ends[0],
                          right.low if right else ends[1], left, right))
    spans, corbels = _stubs(spans, x, f, stretches)
    for k, span in enumerate(spans):
        span.goes = (k > 0, k < len(spans) - 1)
        if span.high - span.low < .10:
            raise Unfit(tr("a span shorter than 10 cm between its supports"))
        m = min(stretches, key=lambda q: max(
            q.ends[0] - span.middle, span.middle - q.ends[1])).member
        many = span.goes[0] or span.goes[1]
        if span.held and (span.high - span.low) / m.height < (
                code.DEEP_CONTINUOUS if many else code.DEEP_SIMPLE):
            raise Unfit(tr("a beam as high as a wall, {ratio} spans to its "
                           "height: it asks for struts and ties (22.4)",
                           ratio=localized(
                               f"{(span.high - span.low) / m.height:.1f}")))
    where = [min(range(len(stretches)), key=lambda k: max(
        stretches[k].ends[0] - q, q - stretches[k].ends[1], 0.0)) for q in x]
    width = np.array([stretches[k].member.width for k in where])
    height = np.array([stretches[k].member.height for k in where])
    how = criteria["design"]
    above, under = _flanges(s, line, spans, spots, stretches, x, width)
    braced = above[1] > 0
    if not how["flange"]:
        above, under = ((width, 0 * x),) * 2
    shapes = [stretches[k].member.ledge for k in where]
    if any(shapes):                       # the ledge is of the beam itself
        under = (np.array([max(u, w + g.left + g.right) if g else u
                           for u, w, g in zip(under[0], width, shapes)]),
                 np.array([max(t, g.deep) if g and t else g.deep if g else t
                           for t, g in zip(under[1], shapes)]))
    hung = _hung(s, line, of, names, rows, stretches, margin, members)
    service, pull = {}, {}
    for kind in ("quasi", "frequent", "rare"):
        found, k = a.combos(kind)
        got = _read(of, k, cuts)
        service[kind] = got[:, :, MY], [c.id for c in found]
        pull[kind] = got[:, :, N]
    own = np.zeros((1, len(a.order)))
    own[0, a.order.index("own")] = 1.0 if "own" in a.order else 0.0
    dead = np.zeros((1, len(a.order)))
    for c in s.cases:
        if c.nature == "dead" and c.id in a.order:
            dead[0, a.order.index(c.id)] = 1.0
    use = service["rare"][0] - _read(of, dead, cuts)[:, :, MY]
    run = Run(
        line.name, line.storey, stretches, holds, spans, hung, x, width,
        height, above, under, f[:, :, N], f[:, :, VZ], f[:, :, MY],
        f[:, :, T], f[:, :, MZ], [c.id for c in names], service,
        _read(of, own, cuts)[:, :, MY], use, concrete,
        max(criteria.cover("beam", m.id) for m in pieces),
        max(criteria.exposure("beam", m.id) for m in pieces),
        max(criteria.aggregate("beam", m.id) for m in pieces), float(
            criteria["hook"]), how, [why for _x, why in corbels],
        dead=_read(of, dead, cuts)[0, :, VZ], braced=braced, pull=pull,
        steady=uses_over(s, line), points=_points(of, rows, margin),
        calm=a.calm(), fires=_fires(s, criteria, line, pieces),
        rules=criteria["beam"])
    run.corbels = corbels
    stands = {n for b in s.bars.values() if b.kind == "column"
              for n in (b.i, b.j)}
    run.posts = tuple(u for u, n, _w in spots if n in stands)
    at_ = {c: k for k, c in enumerate(a.order)}
    run.homes = all(c.sort == "home" for c in s.cases if c.nature == "use"
                    and c.id in at_ and np.abs(
                        of.v[at_[c.id]][:, VZ]).max() > 1e-3)
    if any(shapes):
        from core import ledge
        run.ledge = ledge.held(s, line, run)
        if run.ledge.hang > 0:
            run.notes.append(tr(
                "the load of its ledge, {q} kN/m, is hung up by the stirrups "
                "of the web, over what the shear asks (NBR 6118, 18.3.6 and "
                "22.5.1.4.4)", q=localized(f"{run.ledge.hang:.1f}")))
        if run.ledge.turn > .01:
            run.t = run.t + np.where(run.t < 0, -1.0, 1.0) \
                * run.ledge.twists(run)
            run.notes.append(tr(
                "the load of its ledge, out of the middle of the web, turns "
                "it by {q} kN.m/m: counted in its torsion",
                q=localized(f"{run.ledge.turn:.1f}")))
    if margin > 1 + 1e-9:
        run.notes.append(told(margin))
    if how["short"]:
        run.notes.append(tr(
            "the engineer accepts it with up to {k} % less steel than the "
            "forces ask for; it is not a rule of the code", k=localized(
                f"{how['short'] * 100:g}")))
    _redistribute(run, s)
    _round(run)
    _at_least(run)
    return run


def _at_least(run: Run) -> None:
    """The moments the criteria ask for at the least in each span, P·L²/n, P
    being the load that bends it the most: that of its middle with no moment
    at its ends, and that of its supports, gone a quarter into the span."""
    rules = run.rules
    if not rules["least_low"] and not rules["least_top"]:
        return
    for span in run.spans:
        if not span.held:
            continue
        on = (run.x >= span.a - 1e-9) & (run.x <= span.b + 1e-9)
        k = np.flatnonzero(on)
        s = (run.x[k] - span.a) / (span.b - span.a)
        mid = run.m[:, run.at((span.a + span.b) / 2)]
        bends = mid - (run.m[:, k[0]] + run.m[:, k[-1]]) / 2
        row = int(bends.argmax())
        whole = 8 * float(bends[row])     # P·L²
        if whole <= 0:
            continue
        m = run.m[row, k]
        if rules["least_low"]:
            m = np.where(np.abs(s - .5) <= .25, np.maximum(
                m, 4 * s * (1 - s) * whole / rules["least_low"]), m)
        if rules["least_top"]:
            near = np.minimum(s, 1 - s)
            m = np.where(near < .25, np.minimum(
                m, -(1 - 4 * near) * whole / rules["least_top"]), m)
        run.m[row, k] = m


def _amplified(m, rules: dict) -> np.ndarray:
    """The moments with what the engineer multiplies them by, those that pull
    the bottom and those that pull the top apart: all along, or the more the
    nearer they are to the peak of their span or of their support."""
    out = m.copy()
    for k, here in ((rules["more_low"], m > 0), (rules["more_top"], m < 0)):
        if k > 1 and here.any():
            near = _near_peaks(np.abs(m), here) if rules["peaks"] else 1.0
            out = np.where(here, m * (1 + (k - 1) * near), out)
    return out


def _near_peaks(size, here) -> np.ndarray:
    """How much of the peak of its own stretch ``here`` each place has, row by
    row: from where the moment turns to where it turns again."""
    out = np.zeros_like(size)
    for row, on, got in zip(size, here, out):
        edges = np.flatnonzero(np.diff(np.concatenate(([0], on, [0]))))
        for a, b in zip(edges[::2], edges[1::2]):
            got[a:b] = row[a:b] / max(float(row[a:b].max()), 1e-9)
    return out


def _fires(s, criteria, line, pieces) -> dict:
    """What each piece of a line has to stand in a fire."""
    below = calc_fire.under(s, max(s.nodes[n][2] for n in line.nodes))
    return {m.id: calc_fire.of(criteria, "beam", m.id, below)
            for m in pieces}


def _stubs(spans, x, f, stretches) -> tuple:
    """The spans without the ends that go a little past their support, and
    what to say of them. One that carries something is a corbel."""
    out, corbels = list(spans), []
    for k in (0, -1):
        span = out[k]
        if span.held or span not in out:
            continue
        m = min(stretches, key=lambda q: max(
            q.ends[0] - span.middle, span.middle - q.ends[1])).member
        free = span.high - span.low
        if free > .9 * m.height:
            continue
        here = (x >= span.a - 1e-9) & (x <= span.b + 1e-9)
        shear = float(np.abs(f[:, here, VZ]).max())
        why = tr("an end {free} cm out of its support, no longer than the "
                 "beam is deep, with {v} kN: a corbel, which asks for struts "
                 "and ties (22.5.1)", free=f"{max(free, 0) * 100:.0f}",
                 v=localized(f"{shear:.0f}"))
        if len(out) < 2:
            raise Unfit(why)
        out.remove(span)
        # Nothing but what it weighs, it is a part of the support.
        if shear > 1.5 * m.width * m.height * max(free, .05) * 25.0:
            corbels.append((span.middle, why))
    return out, corbels


def uses_over(s, line) -> tuple | None:
    """What the slabs a line holds are used for, of those that ask for a
    steady floor; None when it holds none."""
    near = LineString([s.nodes[n][:2] for n in line.nodes]).buffer(.10)
    over = [p for p in s.panels if p.storey == line.storey
            and p.area.intersection(near).area > .01]
    if not over:
        return None
    return steady_uses(u for p in over for u in s.uses.get(p.id, ()))


def steady_uses(uses) -> tuple:
    """What some uses (keys of :data:`core.nbr6120.USES`) are for how a floor
    swings."""
    uses = set(uses)
    return tuple(sorted(k for k, some in SWUNG.items() if uses & set(some)))


def _points(of, rows, margin) -> list:
    """Where something comes down on the line at one place: the shear drops
    there."""
    held = [w for w, _n in of.marks]
    out = []
    for k in np.flatnonzero(np.diff(of.x) < 1e-6):
        x = float(of.x[k])
        if any(abs(x - h) < .06 for h in held):
            continue
        drop = rows @ (of.v[:, k, VZ] - of.v[:, k + 1, VZ]) * margin
        if np.abs(drop).max() > .5:
            out.append((x, drop))
    return out


def _on_wall(a, line, of, stretches, cuts, x, f, names, concrete,
             criteria, pieces, margin) -> Run:
    """A beam that lies on a wall all along: it hands its load down where it
    comes, and has the bars the least of the code gives it."""
    low, high = (min(k.ends[0] for k in stretches),
                 max(k.ends[1] for k in stretches))
    ends = [Hold(low, low, low + .10, "wall", tr("wall")),
            Hold(high, high - .10, high, "wall", tr("wall"))]
    service = {}
    for kind in ("quasi", "frequent", "rare"):
        found, k = a.combos(kind)
        service[kind] = (_read(of, k, cuts)[:, :, MY], [c.id for c in found])
    ones = np.ones(len(x))
    zero = np.zeros((1, len(x)))
    m = pieces[0]
    run = Run(
        line.name, line.storey, stretches, ends, [Span(
            float(x[0]), float(x[-1]), low + .10, high - .10, *ends)], [], x,
        m.width * ones, m.height * ones, (m.width * ones, 0 * x),
        (m.width * ones, 0 * x), f[:, :, N], f[:, :, VZ], f[:, :, MY],
        f[:, :, T], f[:, :, MZ], [c.id for c in names], service, zero,
        zero, concrete, max(criteria.cover("beam", q.id) for q in pieces),
        max(criteria.exposure("beam", q.id) for q in pieces),
        max(criteria.aggregate("beam", m.id) for m in pieces), float(
            criteria["hook"]), criteria["design"],
        dead=0 * x, braced=ones > 0, fires=_fires(a.s, criteria, line,
                                                  pieces))
    run.wall = True
    least, most = a.on_walls().get(line.name, (0.0, 0.0))
    run.notes.append(tr(
        "it lies on a wall all along, which takes from {a} to {b} kN/m of it "
        "(characteristic): the wall is not verified", a=localized(
            f"{least:.1f}"), b=localized(f"{most:.1f}")))
    if margin > 1 + 1e-9:
        run.notes.append(told(margin))
    return run


def told(margin: float) -> str:
    """What the engineer asked over the code, in the report."""
    return tr("the forces are multiplied by {k}: the margin of the engineer "
              "and the part of the strength to be used, as the criteria say",
              k=localized(f"{margin:.3g}"))


def _flanges(s, line, spans, spots, stretches, x, width) -> tuple:
    """The slab that works with the beam (14.6.2.2): for each place the
    width and the depth of the flange at its top, and of one at its
    bottom."""
    panels = [(p, p.area.buffer(.01), p.area.buffer(.005))
              for p in s.panels if p.storey == line.storey]
    axes = MultiLineString([(o.a[:2], o.b[:2]) for o in s.bars.values()
                            if o.kind == "beam" and o.storey == line.storey])
    out = [np.array(width), np.zeros(len(x)), np.array(width),
           np.zeros(len(x))]
    pts = sorted({round(q, 6): n for q, n, _w in spots}.items())
    for span in spans:
        both = sum(g or (h is not None and h.kind == "column")
                   for g, h in zip(span.goes, (span.left, span.right)))
        far = (span.b - span.a) * ({0: 1.0, 1: .75, 2: .6}[both]
                                   if span.held else 2.0)
        rays: dict = {}
        for t in (.1, .3, .5, .7, .9):
            q = span.low + t * (span.high - span.low)
            k = max(sum(p <= q for p, _n in pts) - 1, 0)
            k = min(k, len(pts) - 2)
            a, b = (np.array(s.nodes[pts[k + j][1]]) for j in (0, 1))
            here = a + (b - a) * (q - pts[k][0]) / (pts[k + 1][0] - pts[k][0])
            way = (b - a)[:2] / np.hypot(*(b - a)[:2])
            m = min(stretches, key=lambda r: max(
                r.ends[0] - q, q - r.ends[1])).member
            for side in (1, -1):
                normal = side * np.array((-way[1], way[0]))
                edge = here[:2] + normal * m.width / 2
                got = (0.0, 0.0, "")
                for p, room_, whole in panels:
                    if not room_.contains(Point(edge + normal * .02)):
                        continue
                    ray = LineString([edge, edge + normal * 30])
                    cut = ray.intersection(whole)
                    first = min(getattr(cut, "geoms", (cut,)),
                                key=lambda g: g.distance(Point(edge)))
                    room = first.length
                    tip = edge + normal * room
                    shared = axes.distance(Point(tip)) < .15
                    system = p.slab.system
                    thick = p.slab.thickness if system is None else (
                        system.get("topping") or 0.0)
                    top = p.slab.z(*here[:2])
                    # The node is at the top of the beam.
                    high = float(here[2])
                    low = high - m.height * m.long / m.length
                    if thick < .04 - 1e-6:
                        continue
                    if abs(top - high) < .025:
                        face = "above"
                    elif abs(top - p.slab.thickness - low) < .025 \
                            and system is None:
                        face = "under"
                    else:
                        continue
                    reach = min(.1 * far, .5 * (room - m.width / 2)
                                if shared else room)
                    got = (max(reach, 0.0), thick, face)
                rays.setdefault(side, []).append(got)
        here = (x >= span.a - 1e-9) & (x <= span.b + 1e-9)
        for face, k in (("above", 0), ("under", 2)):
            wide, deep = 0.0, []
            for got in rays.values():
                if all(g[2] == face for g in got):
                    wide += min(g[0] for g in got)
                    deep.append(min(g[1] for g in got))
            if deep:
                out[k] = np.where(here, width + wide, out[k])
                out[k + 1] = np.where(here, min(deep), out[k + 1])
    return (out[0], out[1]), (out[2], out[3])


def _hung(s, line, of, names, rows, stretches, margin, members) -> list:
    """The beams that rest on this one between its supports."""
    v = np.tensordot(rows, of.v[:, :, VZ], 1) * margin
    held = {round(w, 2) for w, _n in of.marks}
    out, at = [], 0.0
    for k, node in enumerate(line.nodes):
        if k:
            at += math.dist(s.nodes[line.nodes[k - 1]], s.nodes[node])
        others = [o for o in s.lines if o is not line and node in o.nodes
                  and o.storey == line.storey]
        if not others or any(abs(at - h) < .06 for h in held):
            continue
        near = np.abs(of.x - at) < 1e-3
        left = near & (of.middle < at)
        right = near & (of.middle > at)
        drop = (v[:, left].mean(1) if left.any() else 0.0) - (
            v[:, right].mean(1) if right.any() else 0.0)
        drop = np.atleast_1d(drop)
        i = int(drop.argmax())
        if drop[i] < .5:
            continue
        m = min(stretches, key=lambda q: max(
            q.ends[0] - at, at - q.ends[1])).member
        o = others[0]
        bar = next(s.bars[b] for b in o.bars if node in (s.bars[b].i,
                                                         s.bars[b].j))
        other = members.all.get(bar.piece)
        part, under = 1.0, False
        if isinstance(other, Beam):
            step = other.at[2] - m.at[2]
            under = step < -.02
            if step > 0 and abs(other.at[2] + other.height - m.at[2]
                                - m.height) < .025:
                part = max(1 - step / m.height, 0.0)
        out.append(Hung(at, o.name, float(drop[i]), part, names[i].id,
                        under, bar.width / 2))
    return out


def _redistribute(run: Run, s) -> None:
    """The moments over the inner supports brought down, and the spans given
    what they lose (14.6.4.3)."""
    kept = float(run.how["redistribute"])
    least = .75
    run.kept = max(kept, least)
    if run.kept > 1 - 1e-9:
        return
    if kept < least - 1e-9:
        run.notes.append(tr(
            "the moments over the supports go down by {a} %, not {b} %: it is "
            "the most there is (14.6.4.3)", a=f"{(1 - least) * 100:.0f}",
            b=f"{(1 - kept) * 100:.0f}"))
    # The root of a cantilever keeps all of its own, and in service the
    # moments are those of the analysis (14.5.3).
    inner = [p.right for p, q in zip(run.spans, run.spans[1:])
             if p.held and q.held]
    xs = [h.x for h in run.holds]
    tops = np.zeros((len(run.m), len(xs)))
    for h in inner:
        near = np.abs(run.x - h.x) < SAME
        tops[:, xs.index(h.x)] = np.maximum(-run.m[:, near].min(1), 0) * (
            1 - run.kept)
    run.m += np.stack([np.interp(run.x, xs, row) for row in tops])
    for i, (p, q) in enumerate(zip(xs, xs[1:])):
        here = (run.x > p + 1e-9) & (run.x < q - 1e-9)
        run.v[:, here] += ((tops[:, i + 1] - tops[:, i]) / (q - p))[:, None]


def _round(run: Run) -> None:
    """The moments over a support as wide as it is (14.6.3): not more than
    at its faces, nor than the peak less R·t/8."""
    for h in run.holds:
        here = (run.x > h.low + 1e-9) & (run.x < h.high - 1e-9)
        if not here.any() or h.kind == "other":
            continue
        i, j = run.at(h.low), run.at(h.high)
        wide = h.high - h.low
        for m in (run.m, *(q for q, _n in run.service.values())):
            faces = np.minimum(np.minimum(m[:, i], m[:, j]), 0)
            peak = np.minimum(m[:, here].min(1), 0)
            react = np.abs(run.v[:, i] - run.v[:, j]) if m is run.m else 0.0
            least = np.minimum(np.minimum(faces, peak + react * wide / 8),
                               0)
            m[:, here] = np.maximum(m[:, here], least[:, None])


# ---- what the forces ask for ----------------------------------------------------------------

def _deep(run: Run, rods, low: bool) -> np.ndarray:
    """How deep the middle of the steel of a face is from it, by place."""
    out = np.full(len(run.x), run.cover + .005 + .0075)
    up = [r for r in rods if not r.side and (
        r.z < run.height[run.at((r.a + r.b) / 2)] / 2) == low]
    area, lift = np.zeros(len(run.x)), np.zeros(len(run.x))
    for r in up:
        here = (run.x >= r.a) & (run.x <= r.b)
        area += here * r.area
        lift += here * r.area * (r.z if low else run.height - r.z)
    return np.where(area > 0, lift / np.maximum(area, 1e-12), out)


@dataclass
class Asked:
    """What the forces ask for, by place."""

    #: m² at the bottom and at the top, and which combination.
    low: np.ndarray
    high: np.ndarray
    of_low: np.ndarray
    of_high: np.ndarray
    #: The same with the diagram gone along (17.4.2.2 c).
    low_far: np.ndarray
    high_far: np.ndarray
    #: The least where a face is pulled the most, already in the ones above.
    least_low: np.ndarray
    least_high: np.ndarray
    #: Stirrups, m² on a metre: all the legs, and one leg for the torsion.
    hoops: np.ndarray
    leg: np.ndarray
    of_hoops: np.ndarray
    least_hoops: np.ndarray
    #: On each side of it, m² (torsion).
    sides: np.ndarray
    #: What is used of the struts, and the shear over VRd2 at each place.
    struts: np.ndarray
    of_struts: np.ndarray
    ratio: np.ndarray
    #: Neutral axis over d, the deepest of each face.
    axis: np.ndarray
    #: How far the diagrams of each span are moved, and that over d.
    shift: list
    lever: list
    d_low: np.ndarray
    d_high: np.ndarray
    #: Where it is the least of the code that rules, and not the moment.
    ruled_low: np.ndarray
    ruled_high: np.ndarray
    #: ``low_far`` and ``high_far`` by the forces alone, without the least.
    pulled_low: np.ndarray = None
    pulled_high: np.ndarray = None


def _least(run: Run, steel: str, low: bool, d) -> np.ndarray:
    """The least steel of a pulled face (17.3.5.2.1)."""
    out = code.least_ratio(run.concrete, steel) * run.width * run.height
    # A flange that is pulled takes more to crack: as wide as the length that
    # is pulled lets it be (14.6.2.2, by the diagram of moments).
    thick = (run.under if low else run.above)[1]
    pulled = thick > 0
    other = (run.above if low else run.under)
    if pulled.any() or (other[1] > 0).any():
        i, y = _gross(run if low else replace(run, above=(
            _over_supports(run), run.above[1])))
        reach = y if low else run.height - y
        want = cs.least_moment(run.concrete, i / reach)
        flange = other
        a, _p, _x = cs.flexure(run.concrete, code.fyd(steel), want,
                               run.width, d, flange=flange)
        tee = (thick > 0) | (other[1] > 0)
        out = np.where(tee, np.maximum(a, .0015 * run.width * run.height),
                       out)
    return out


def _over_supports(run: Run) -> np.ndarray:
    """The width of the flange over each support: a tenth on each side of the
    distance between the places without moment about it."""
    wide = np.array(run.above[0], float)
    top = run.m.min(0) < -1e-6
    for p, q in zones(run):
        here = (run.x >= p - 1e-9) & (run.x <= q + 1e-9)
        x = run.x[here & top]
        if not len(x):
            continue
        far = x.max() - x.min()
        if p <= run.x[0] + 1e-6 or q >= run.x[-1] - 1e-6:
            far *= 2                      # the other half is in the column
        wide[here] = np.minimum(wide[here], run.width[here] + .2 * far)
    return wide


def _gross(run: Run) -> tuple:
    """The inertia of the whole section and how high its middle is."""
    b, h = run.width, run.height
    parts = [(b * h, h / 2, b * h ** 3 / 12)]
    for (wide, thick), top in ((run.above, True), (run.under, False)):
        a = (wide - b) * thick
        parts.append((a, h - thick / 2 if top else thick / 2,
                      (wide - b) * thick ** 3 / 12))
    area = sum(p[0] for p in parts)
    y = sum(p[0] * p[1] for p in parts) / area
    return sum(i + a * (c - y) ** 2 for a, c, i in parts), y


def axis_most(run: Run) -> np.ndarray:
    """The deepest neutral axis over d, by place: less by the supports whose
    moments were brought down (14.6.4.3)."""
    out = np.full(len(run.x), cs.DEEPEST)
    if run.kept < 1 - 1e-9:
        for h in run.holds:
            here = (run.x > h.low - .5 * run.height) & (
                run.x < h.high + .5 * run.height)
            out = np.where(here, cs.neutral_most(run.kept), out)
    return out


def shear_of(run: Run, d: float, width: float, boost: float = 1.0
             ) -> cs.Shear:
    how = run.how
    return cs.Shear(run.concrete, width, d, how["angle"],
                    how["model"] == 2, boost)


def asked(run: Run, rods=(), hoop: tuple = ("CA-60", .005),
          steel: str = "CA-50") -> Asked:
    """The steel the forces ask for with the depths of ``rods``."""
    c, fy = run.concrete, code.fyd(steel)
    deep_low, deep_high = (_deep(run, rods, low) for low in (True, False))
    d_low, d_high = run.height - deep_low, run.height - deep_high
    held, _t = hoop
    most = axis_most(run)
    down, up = np.maximum(run.m, 0), np.maximum(-run.m, 0)
    n = run.n
    # A small pull or push is of the rounding of the rigid floor.
    n = np.where(np.abs(n) < .001 * run.width * run.height * c.fcd, 0.0, n)
    a1, p1, x1 = cs.flexure(c, fy, down, run.width, d_low, d2=deep_high,
                            flange=run.above, most=most, n=n,
                            arm=d_low - run.height / 2)
    a2, p2, x2 = cs.flexure(c, fy, up, run.width, d_high, d2=deep_low,
                            flange=run.under, most=most, n=n,
                            arm=d_high - run.height / 2)
    pos = run.m >= 0
    least_low = _least(run, steel, True, d_low)
    least_high = _least(run, steel, False, d_high)
    some = 1e-3 * run.width * run.height ** 2 * c.fctm
    more_low = _raised(a1, least_low, run.m.max(0) > some)
    more_high = _raised(a2, least_high, run.m.min(0) < -some)
    a1, a2 = a1 * more_low, a2 * more_high
    low = np.where(pos, a1, p2)
    high = np.where(pos, p1, a2)
    d = np.minimum(d_low, d_high)
    # Pulled all over, the concrete takes no shear (17.4.2.2 b).
    alone = np.where((n > 0) & (np.where(pos, x1, x2) <= 0), 0.0, 1.0)
    # Shear and torsion, a stretch of one section at a time.
    hoops, leg, of_hoops = (np.zeros(len(run.x)) for _k in range(3))
    least_hoops, sides = np.zeros(len(run.x)), np.zeros(len(run.x))
    struts, of_struts, ratio = (np.zeros(len(run.x)) for _k in range(3))
    flat = np.zeros(run.m.shape)
    shift, lever = [], []
    v_hoops = _near_supports(run, d)
    for span in run.spans:
        here = (run.x >= span.a - 1e-9) & (run.x <= span.b + 1e-9)
        clear = here & (run.x >= span.low - 1e-9) & (
            run.x <= span.high + 1e-9)
        v, t = np.abs(run.v), np.abs(run.t)
        far = over = 0.0
        # Each section of the span by itself.
        for b, h in sorted({(float(run.width[k]), float(run.height[k]))
                            for k in np.flatnonzero(clear if clear.any()
                                                    else here)}):
            mine = here & (np.abs(run.width - b) < 1e-9) & (
                np.abs(run.height - h) < 1e-9)
            dd = float(d[mine].min())
            s = shear_of(run, dd, b, alone)
            tube = cs.Torsion.of(c, b, h, run.cover + _t + .005, run.how[
                "angle"] if run.how["model"] == 2 else 45.0)
            forgets = max(float(run.how["no_torsion"]), 1e-3)
            turns = np.where(t < forgets * tube.strut, 0.0, t)
            whole = v / s.strut + turns / tube.strut
            by_t = tube.leg(turns, held)
            need = s.stirrups(v_hoops, held) + 2 * by_t
            if run.ledge is not None:
                need = need + run.ledge.hang / cs.stirrup_stress(held)
            i = need.argmax(0)
            at = np.arange(len(run.x))
            hoops = np.where(mine, need[i, at], hoops)
            of_hoops = np.where(mine, i, of_hoops)
            leg = np.where(mine, by_t.max(0), leg)
            least_hoops = np.where(mine, s.least(held), least_hoops)
            i = whole.argmax(0)
            struts = np.where(mine & clear, whole[i, at], struts)
            of_struts = np.where(mine, i, of_struts)
            ratio = np.where(mine, v.max(0) / s.strut, ratio)
            along = np.maximum(tube.along(turns, steel), np.where(
                turns > 0, tube.least_along(steel), 0))
            flat = np.where(mine[None, :], along * tube.sides[0], flat)
            sides = np.where(mine, (along * tube.sides[1]).max(0), sides)
            if (mine & clear).any():
                top = float(v[:, mine & clear].max())
                got = shear_of(run, dd, b).shift(top)
                far, over = max(far, got), max(over, got / dd)
        shift.append(far)
        lever.append(over)
    sides[free_end(run)] = 0.0
    # Where the bending presses, it takes what the torsion pulls
    # (17.7.1.3).
    pressed = np.abs(run.m) / (.9 * d) / fy
    low = low + np.where(pos, flat, np.maximum(flat - pressed, 0))
    high = high + np.where(pos, np.maximum(flat - pressed, 0), flat)
    of_low, of_high = low.argmax(0), high.argmax(0)
    low, high = low.max(0), high.max(0)
    # What the engineer accepts without; never of the least of the code.
    part = 1 - float(run.how["short"])
    low = np.where(more_low > 1, low, low * part)
    high = np.where(more_high > 1, high, high * part)
    return Asked(
        low, high, of_low, of_high, _along(run, low, shift),
        _along(run, high, shift), least_low, least_high, hoops, leg,
        of_hoops.astype(int), least_hoops, sides, struts,
        of_struts.astype(int), ratio, np.maximum(
            np.where(pos, x1, 0).max(0), np.where(pos, 0, x2).max(0)),
        shift, lever, d_low, d_high, more_low > 1 + 1e-6,
        more_high > 1 + 1e-6, _along(run, low / more_low, shift),
        _along(run, high / more_high, shift))


def zones(run: Run) -> list[tuple]:
    """The parts of the line the top bars of each support are in: from the
    middle of a span to that of the next."""
    cuts = [float(run.x[0]), *(s.middle for s in run.spans if s.held),
            float(run.x[-1])]
    return [(p, q) for p, q in zip(cuts, cuts[1:]) if q - p > .05]


def _raised(need, least, where) -> np.ndarray:
    """What the steel of each place is multiplied by, for it to be no less
    than the least wherever that face is pulled (17.3.5.2.1)."""
    top = need.max(0)
    some = where & (top > 1e-9)
    return np.where(some, np.maximum(1.0, least / np.maximum(top, 1e-9)), 1.0)


def _near_supports(run: Run, d) -> np.ndarray:
    """The shear the stirrups are for: near a column no more than half of
    the depth from its face (17.4.1.2.1 a)."""
    v = np.abs(run.v)
    out = v.copy()
    if not run.how["near"]:
        return out
    loads = [h.x for h in run.hung]
    for h in run.holds:
        for way, face in ((-1, h.low), (1, h.high)):
            half = float(d[run.at(face)]) / 2
            far = face + way * half
            zone = (run.x >= min(h.x, far) - 1e-9) & (
                run.x <= max(h.x, far) + 1e-9)
            if way > 0:
                zone &= run.x >= h.x - 1e-9
            if h.kind != "column" or not run.x[0] < far < run.x[-1] or any(
                    min(face, far) - .01 <= q <= max(face, far) + .01
                    for q in loads):
                # What holds it from the side does not press it.
                j = run.at(face + way * .01)
                inside = (run.x > min(h.x, face)) & (run.x < max(h.x, face))
                out[:, inside] = v[:, [j]]
                continue
            # What comes down at one place that near counts by how far it is
            # from the axis (17.4.1.2.1 b); what is spread, at d/2.
            # The part of it that goes to the other support is already taken
            # off past it.
            span = next((k for k in run.spans if k.a - 1e-6 <= far <= k.b
                         + 1e-6), run.spans[0])
            some = way * run.v[:, [run.at(far)]]
            for q, p in run.points:
                if min(h.x, far) < q < max(h.x, far):
                    a = abs(q - h.x)
                    away = a / (span.b - span.a) if span.held else 0.0
                    some = some + np.abs(p)[:, None] * (away + (
                        1 - away) * min(a / (4 * half), 1.0))
            out[:, zone] = np.minimum(v[:, zone], np.maximum(some, 0))
    return out


def tip_load(run: Run, span) -> np.ndarray | None:
    """What comes down at one place near the tip of a cantilever, by
    combination: not what a slab hands over all along."""
    tip = span.high if span.right is None else span.low
    h = float(run.height[run.at(span.middle)])
    some = [p for q, p in run.points if abs(q - tip) < h]
    v = np.abs(run.v[:, run.at(tip)])
    if v.max() > .5 and (not run.braced[run.at(tip)] or any(
            abs(q - tip) < h for q in (*run.posts, *(
                g.x for g in run.hung)))):
        some.append(v)
    return sum(np.abs(p) for p in some) if some else None


def free_end(run: Run) -> np.ndarray:
    """The places at the tips of cantilevers where the bars are turning: a
    depth of the beam, a quarter of the cantilever at the most."""
    out = np.zeros(len(run.x), bool)
    for span in run.spans:
        if span.held:
            continue
        long = span.high - span.low
        h = float(run.height[run.at(span.middle)])
        far = min(h, .25 * long)
        out |= (run.x > span.high - far) if span.right is None else (
            run.x < span.low + far)
    return out


def _along(run: Run, need, shift) -> np.ndarray:
    """``need`` gone along by its shift, within each span and over its
    supports."""
    out = need.copy()
    for span, far in zip(run.spans, shift):
        here = (run.x >= span.a - 1e-9) & (run.x <= span.b + 1e-9)
        x = run.x[here]
        near = np.abs(x[:, None] - x[None, :]) <= far + 1e-9
        out[here] = np.maximum(out[here], np.where(
            near, need[here], 0.0).max(1))
    out[free_end(run)] = 0.0
    return out


# ---- what the bars are worth ---------------------------------------------------------------

def _hooked(run: Run, r: Rod, end: int) -> bool:
    """Whether the bend at an end helps (9.4.2.3, 9.4.2.5): its whole straight
    end, and three diameters of concrete beside it."""
    if r.legs[end] < code.hook_leg(r.steel, r.d) - 2e-3:
        return False
    if r.side:                            # bent flat, with the beam around it
        return True
    return concrete_beside(run, r, end) >= 3 * r.d - 5e-4


def concrete_beside(run: Run, r: Rod, end: int) -> float:
    """How much concrete there is beside the bend at an end of a bar, square
    to it: that of the beam, or of what holds it."""
    j = run.at(r.b if end else r.a)
    beside = run.width[j] / 2 - abs(r.v) - r.d / 2
    x = r.b if end else r.a
    for h in run.holds:
        if h.low - .02 <= x <= h.high + .02:
            s = run.stretch(x)
            for q in (*s.member.supports, *s.member.inner):
                if q and q.id == h.piece:
                    u = s.u(x) * s.cos
                    beside = q.beside(u - math.copysign(.01, u - q.near)
                                      if abs(u - q.far) < .05 else u,
                                      r.v * s.way) - r.d / 2
    return beside


def holding_of(run: Run, r: Rod, end: int) -> float:
    """The length over which an end of a bar comes to take all it can."""
    x = r.b if end else r.a
    h = run.height[run.at(x)]
    lb = code.basic_anchorage(run.concrete, r.steel, r.d,
                              code.good_bond(h, r.z))
    hold = next((k for k in run.holds if k.low - .02 <= x <= k.high + .02),
                None)
    return max((.7 if _hooked(run, r, end) else 1.0) * lb, 10 * r.d + 1e-3)


def curved_in(run: Run, r: Rod, end: int, rods=()) -> tuple | None:
    """Of a top bar bent down into the last column: what its curve and its leg
    add to its length, how much of its stress the curve may take and how far
    from its end the curve begins (18.2.2; 9.4.2.4, along the bar). None when
    it is not one."""
    x = r.b if end else r.a
    hold = next((k for k in run.holds if k.low - .02 <= x <= k.high + .02),
                None)
    if r.side or hold is None or hold.kind != "column" or r.legs[
            end] <= 0 or r.z < run.height[run.at(x)] / 2:
        return None
    into = abs(x - (hold.low if end else hold.high))
    # Bars over one another bend in one plane: the pin of each is that of
    # all of them where they are near.
    near = 2 * code.clear_between(r.d, run.aggregate, True) + r.d
    many = 1 + sum(o is not r and not o.side and abs(o.v - r.v) < r.d / 2
                   and 0 < abs(o.z - r.z) < near and o.legs[end] > 0
                   and abs((o.b if end else o.a) - x) < .05 for o in rods)
    asks = CURVED[r.steel] * many
    bend = min((asks + 1) * r.d / 2, into)
    pin = 2 * bend / r.d - 1
    if pin < code.pin(r.steel, r.d) / r.d - 1e-6:
        return None
    more = r.legs[end] - (2 - math.pi / 2) * bend
    return more, min(pin / asks, 1.0), bend


def worth(run: Run, rods, low: bool, side: bool = False) -> np.ndarray:
    """The steel of a face that works, by place: a bar grows from ten
    diameters past its end (18.3.2.3.1) to where it is held for all it
    takes."""
    out = np.zeros(len(run.x))
    for r in rods:
        if r.side != side or (not side and (
                r.z < run.height[run.at((r.a + r.b) / 2)] / 2) != low):
            continue
        grow = 1.0
        for end, away in ((0, run.x - r.a), (1, r.b - run.x)):
            whole = holding_of(run, r, end)
            none = 0.0 if r.legs[end] > 0 else 10 * r.d
            part = np.clip((away - none) / (whole - none), 0, 1)
            curve = curved_in(run, r, end, rods)
            if curve is not None:
                more, most, bend = curve
                lb = code.basic_anchorage(run.concrete, r.steel, r.d,
                                          code.good_bond(run.height[run.at(
                                              r.b if end else r.a)], r.z))
                part = np.maximum(part, np.where(away > 0, np.clip(
                    np.minimum((away + more) / lb, most + np.maximum(
                        away - bend, 0) / lb), 0, 1), 0))
            grow = grow * part
        out += r.area * grow
    return out


def needed(run: Run, want, rods, low: bool) -> np.ndarray:
    """What a face asks for where it is held against what its bars are worth:
    what the forces ask for, and the least of the code, which is of the bars
    that are there, held for all they take or not (17.3.5.1)."""
    pulled, whole = (want.pulled_low, want.low_far) if low else (
        want.pulled_high, want.high_far)
    there = np.zeros(len(run.x))
    for r in rods:
        if not r.side and (r.z < run.height[run.at(
                (r.a + r.b) / 2)] / 2) == low:
            there += r.area * ((run.x >= r.a) & (run.x <= r.b))
    return np.maximum(pulled, np.minimum(whole, whole * worth(
        run, rods, low) / np.maximum(there, 1e-12)))


def stirrups_at(run: Run, hoops) -> tuple:
    """The steel of the stirrups on a metre and the area of one leg on a
    metre, by place."""
    out, leg = np.zeros(len(run.x)), np.zeros(len(run.x))
    rows: dict = {}
    cot = shear_of(run, 1.0, 1.0).cot
    for h in hoops:
        k = round(h.x, 3)
        a, one = rows.get(k, (0.0, 0.0))
        rows[k] = (a + h.works(cot), one + (
            code.area(h.d) if h.lean > 89 else 0.0))
    at = sorted(rows)
    for a, b in zip(at, at[1:]):
        gap = b - a
        if gap < 5e-3:
            continue
        here = (run.x >= a - 1e-9) & (run.x <= b + 1e-9)
        for k, row in ((0, out), (1, leg)):
            row[here] = np.maximum(row[here], (rows[a][k] + rows[b][k]) / 2
                                   / gap)
    return out, leg


# ---- the verification --------------------------------------------------------------------------

@dataclass
class Verdict(Judged):
    """What was found of a line: ``rows`` of ``(where, check)``, and the
    curves the window draws."""

    run: Run
    rows: list
    asked: Asked
    low: np.ndarray
    high: np.ndarray
    hoops: np.ndarray
    sags: list
    rods: list = field(default_factory=list)
    stirrups: list = field(default_factory=list)

    @property
    def checks(self) -> list:
        return [c for _x, c in self.rows]


def _used(need: float, have: float) -> float:
    """What is asked for over what there is; ten times when there is
    none."""
    return min(float(need) / max(float(have), 1e-12), 10.0)


def _n(value: float, places: int = 1) -> str:
    return localized(f"{value:.{places}f}")


def _m(x: float) -> str:
    return localized(f"{x:.2f}") + " m"


def _most(run, rows, name, clause, need, have, where, whose, unit) -> None:
    """The place of ``where`` at which ``have`` is the least of what is asked
    for."""
    if not where.any():
        return
    k = np.flatnonzero(where)
    used = np.where(need[k] > (NOTHING if unit == "cm²" else 1e-9), need[k] / np.maximum(have[k], 1e-12), 0)
    j = k[int(used.argmax())]
    if need[j] <= (NOTHING if unit == "cm²" else 1e-9):
        return
    rows.append((float(run.x[j]), compared(
        name, clause, float(have[j]), float(need[j]), unit=unit, slack=max(
            5e-7, .001 * need[j]), used=_used(need[j], have[j]),
        note=tr("at {x}, {combination}", x=_m(run.x[j]),
                combination=run.names[int(whose[j])]))))


def at_ends(run: Run) -> np.ndarray:
    """The places over the last supports, where a bar is held and not yet
    pulled: :func:`_ends` answers for them."""
    out = np.zeros(len(run.x), bool)
    for span in run.spans:
        for h, goes in zip((span.left, span.right), span.goes):
            if h is not None and not goes:
                out |= (run.x >= h.low - 1e-9) & (run.x <= h.high + 1e-9)
    return out


def verify(run: Run, rods, hoops, ledge_bars=None) -> Verdict:
    """The bars held against the forces; ``ledge_bars`` are those of its
    ledge."""
    steel = next((r.steel for r in rods if not r.side), "CA-50")
    held = (hoops[0].steel, hoops[0].d) if hoops else ("CA-60", .005)
    want = asked(run, rods, held, steel)
    low, high = worth(run, rods, True), worth(run, rods, False)
    have, leg = stirrups_at(run, hoops)
    rows: list = []
    for span in run.spans:
        # A whisker off the faces: over a support the next span answers.
        inside = (run.x >= span.low - 1e-9) & (run.x <= span.high + 1e-9)
        over = (run.x >= span.a - 1e-9) & (run.x <= span.b + 1e-9)
        ends = at_ends(run)
        _most(run, rows, "Bottom steel", "17.2.2", needed(
            run, want, rods, True), low, over & ~ends, want.of_low, "cm²")
        _most(run, rows, "Top steel", "17.2.2", needed(
            run, want, rods, False), high, over & ~ends, want.of_high, "cm²")
        _shear(run, rows, want, have, leg, inside, span, hoops)
        if not run.wall:
            _ends(run, rows, want, rods, span, steel)
        _sides(run, rows, want, rods, inside)
    _hanging(run, rows, want, hoops)
    _tips(run, rows, want, rods, steel)
    if run.wall:
        _laid(run, rows, rods)
    else:
        _slender(run, rows)
    sags = _sags(run, rows, rods)
    _cracks(run, rows, rods)
    _sideways(run, rows, rods, steel)
    _flange(run, rows)
    rows += [(x, Check("Corbel at its end", "22.5.1", UNVERIFIED, unit="",
                       note=why)) for x, why in run.corbels]
    if run.ledge is not None:
        from core import ledge
        rows += ledge.verify(run.ledge, run, ledge_bars)
    return Verdict(run, rows, want, low, high, have, sags, list(rods),
                   list(hoops))


def _shear(run, rows, want, have, leg, inside, span, hoops) -> None:
    k = np.flatnonzero(inside)
    if not len(k):
        return
    j = k[int(want.struts[k].argmax())]
    rows.append((float(run.x[j]), compared(
        "Pressed struts, shear and torsion", "17.7.2.2", float(
            want.struts[j]), 1.0, False, "", slack=1e-3,
        used=float(want.struts[j]), note=tr(
            "at {x}, {combination}", x=_m(run.x[j]),
            combination=run.names[want.of_struts[j]]))))
    need = np.maximum(want.hoops, want.least_hoops)
    # The first stirrup stands a little past the face.
    first = min((h.x for h in hoops if span.low - .01 <= h.x), default=0)
    last = max((h.x for h in hoops if h.x <= span.high + .01), default=0)
    _most(run, rows, "Stirrups, shear and torsion", "17.4.2.1", need, have,
          inside & (run.x >= min(first, span.low + .15)) & (
              run.x <= max(last, span.high - .15)), want.of_hoops, "cm²/m")
    _most(run, rows, "Outer leg of the stirrups, torsion", "17.5.1.6",
          want.leg, leg, inside & (run.x >= first) & (run.x <= last),
          want.of_hoops, "cm²/m")
    d = float(np.minimum(want.d_low, want.d_high)[k].min())
    leans = next((h.lean for h in hoops if h.lean < 89), 0.0)
    if want.leg[k].max() > 1e-7 and any(
            h.hook < 135 - 1 for h in hoops
            if h.lean > 89 and span.low <= h.x <= span.high):
        rows.append((span.middle, Check(
            "Hooks of the stirrups under torsion", "18.3.4", FAIL, unit="",
            note=tr("torsion asks for hooks at 135°"), fix="hooks")))
    if leans and want.leg[k].max() > 1e-7:
        rows.append((span.middle, Check(
            "Torsion with a lattice girder", "18.3.4", FAIL, unit="",
            note=tr("torsion asks for stirrups closed all round"))))
    at = sorted({round(h.x, 3) for h in hoops
                 if span.low - 5e-3 <= h.x <= span.high + 5e-3})
    gaps = [(b - a, (a + b) / 2) for a, b in zip(at, at[1:])] + [
        (at[0] - span.low, span.low), (span.high - at[-1], span.high)] \
        if at else [(span.high - span.low, span.middle)]
    for hard in (False, True):
        those = [g for g in gaps if (want.ratio[run.at(g[1])] > .67) == hard]
        if those:
            gap, x = max(those)
            most = code.beam_stirrups(d, hard)
            if leans:                     # as bent bars (18.3.3.3.2)
                most = .6 * d * (1 + 1 / math.tan(math.radians(leans)))
            rows.append((x, compared(
                "Distance between stirrups", "18.3.3.3.2" if leans
                else "18.3.3.2", gap, most, False, fix="stirrups")))
    wide = max((h.apart for h in hoops if span.low <= h.x <= span.high),
               default=0.0)
    if wide:
        rows.append((span.middle, compared(
            "Distance between legs of the stirrups", "18.3.3.2", wide,
            code.beam_legs(d, bool((want.ratio[k] > .20).any())), False,
            fix="legs")))


def _ends(run, rows, want, rods, span, steel) -> None:
    """The bottom steel at the supports of a span (18.3.2.4)."""
    k = np.flatnonzero((run.x >= span.a) & (run.x <= span.b))
    if not len(k):
        return
    mid = k[int(want.low[k].argmax())]
    whole = float(want.low[mid]) if run.m[:, mid].max() > 0 else 0.0
    most = float(run.m[:, k].max())
    low = [r for r in rods if not r.side and r.z < run.height[mid] / 2]
    for end, (h, goes) in enumerate(zip((span.left, span.right), span.goes)):
        if h is None or h.kind == "other" or not span.held:
            continue
        face = span.high if end else span.low
        way = 1 if end else -1
        j = run.at(face)
        there = [r for r in low if r.a < span.middle < r.b or (
            r.b > face > r.a)]
        got, least_into = 0.0, math.inf
        for r in there:
            into = ((r.b if end else r.a) - face) * way
            if into < (10 * r.d if goes else .05) - 5e-3:
                continue
            got += r.area
            least_into = min(least_into, into)
        # A third of the steel of the span, or a quarter where the moment
        # over the support is large (18.3.2.4 c).
        over = float(-run.m[:, run.at(h.x)].min())
        part = 1 / 4 if over > .5 * most else 1 / 3
        if whole > 0:
            rows.append((face, compared(
                "Bottom steel carried into the supports", "18.3.2.4", got,
                whole * part, unit="cm²", slack=1e-7,
                used=_used(whole * part, got))))
        if goes:
            continue
        # At the last support, what the struts push out (18.3.2.4 b).
        k = next(i for i, q in enumerate(run.spans) if q is span)
        d = float(want.d_low[j])
        i = run.at(h.x)
        pull = want.lever[k] * np.abs(run.v[:, i]) + np.maximum(run.n[:, i], 0) \
            + np.maximum(run.m[:, i], 0) / (.9 * d)
        c = int(pull.argmax())
        need = float(pull[c]) / code.fyd(steel)
        got, short = 0.0, 0.0
        # Where the column is turned, from its face beside the bars.
        inner = (h.within or (h.low, h.high))[0 if end else 1]
        for r in there:
            into = ((r.b if end else r.a) - inner) * way
            if into < .05 - 5e-3:
                continue                  # it stops at the face
            lb = code.basic_anchorage(run.concrete, r.steel, r.d, True)
            hook = r.legs[end] >= code.hook_leg(r.steel, r.d) - 2e-3
            # With 7 cm of concrete beside the hook, and loads that are seldom
            # all there, as those of homes, its length does not count
            # (18.3.2.4.1).
            sure = hook and run.homes and concrete_beside(
                run, r, end) >= .07 - 5e-4
            least = code.hook_on_support(r.d, r.steel) if sure else max(
                .3 * lb, 10 * r.d, .10, *([code.least_on_support(
                    lb, r.d, r.steel)] if hook else []))
            if sure and into >= least - 5e-3:
                got += r.area
                continue
            if into < least - 5e-3:
                short = max(short, least)
                continue
            got += r.area * min(into / holding_of(run, r, end), 1.0)
        note = tr("{force} kN to be held, {combination}", force=localized(
            f"{pull[c]:.1f}"), combination=run.names[c])
        if short:
            note += "; " + tr("the bars go in less than the least, {least}",
                              least=localized(f"{short * 100:.1f} cm"))
        if short:
            rows.append((h.x, Check(
                "Bars that go in the last support", "18.3.2.4.1", FAIL,
                least_into, short, note=tr("they stop at its face or go in "
                                           "as far as the least"))))
        rows.append((h.x, compared(
            "Bottom steel held at the last support", "18.3.2.4.1", got, need,
            unit="cm²", slack=max(1e-7, .001 * need), used=_used(need, got),
            note=note, how=(
                f"Fsd = (al/d)·Vd + Nd = {_n(want.lever[k], 2)}·"
                f"{_n(abs(run.v[c, i]))} + {_n(max(run.n[c, i], 0))} = "
                f"{_n(pull[c])} kN; As = Fsd/fyd = {_n(need * 1e4, 2)} "
                f"cm²"))))


def _tips(run, rows, want, rods, steel) -> None:
    """The top bars held at the tip of a cantilever under a load that comes
    down there: what its strut pushes out (18.3.2.4 b)."""
    for k, span in enumerate(run.spans):
        if span.held:
            continue
        load = tip_load(run, span)
        if load is None:
            continue
        end = span.right is None
        tip = span.high if end else span.low
        at = next((q for q, _p in run.points if abs(q - tip) < float(
            run.height[run.at(span.middle)])), tip)
        way = 1 if end else -1
        # From the inner face of the beam that comes down there.
        at -= way * next((g.half for g in run.hung if abs(g.x - at) < .10),
                         0.0)
        c = int(load.argmax())
        need = want.lever[k] * float(load[c]) / code.fyd(steel)
        got = 0.0
        for r in rods:
            j = run.at((r.a + r.b) / 2)
            if r.side or r.z < run.height[j] / 2:
                continue
            into = ((r.b if end else r.a) - at) * way
            if into > 0 and r.a < span.middle < r.b:
                got += r.area * min(into / holding_of(run, r, end), 1.0)
        rows.append((tip, compared(
            "Top steel held at the tip", "18.3.2.4", got, need, unit="cm²",
            slack=max(1e-7, .001 * need), used=_used(need, got), note=tr(
                "{force} kN come down there, {combination}", force=_n(
                    load[c]), combination=run.names[c]))))


def _sides(run, rows, want, rods, inside) -> None:
    """The bars of the sides for torsion (17.5.1.6)."""
    if run.wall:                          # its ends turn with the wall
        inside = inside & (run.x > run.x[0] + run.height) & (
            run.x < run.x[-1] - run.height)
    if not (want.sides[inside] > 1e-9).any():
        return
    have = worth(run, rods, True, side=True) / 2
    k = np.flatnonzero(inside)
    j = k[int((want.sides[k] / np.maximum(have[k], 1e-12)).argmax())]
    rows.append((float(run.x[j]), compared(
        "Bars on each side, torsion", "17.5.1.6", float(have[j]), float(
            want.sides[j]), unit="cm²", slack=1e-7, used=_used(
                want.sides[j], have[j]))))


def _hanging(run, rows, want, hoops) -> None:
    """The stirrups that hang the beams that rest on this one (18.3.6)."""
    for g in run.hung:
        j = run.at(g.x)
        half = float(run.height[j]) / 2
        a = max(g.x - half, float(run.x[0]))
        b = min(g.x + half, float(run.x[-1]))
        there = sum(h.area for h in hoops if a - 1e-6 <= h.x <= b + 1e-6)
        here = (run.x >= a) & (run.x <= b)
        need = float(np.maximum(want.hoops[here], want.least_hoops[
            here]).mean()) * (b - a)
        steel = hoops[0].steel if hoops else "CA-60"
        hang = g.force * g.part / cs.stirrup_stress(steel)
        rows.append((g.x, compared(
            "Hanging steel where other beams rest on it", "18.3.6", there,
            need + hang, unit="cm²", slack=.02 * (need + hang), used=_used(
                need + hang, there), note=tr(
                    "{name} puts {force} kN on it, {combination}",
                    name=g.name, force=localized(f"{g.force:.1f}"),
                    combination=g.combination), how=(
                        f"As = Asw + {_n(g.part, 2)}·Fd/fywd = "
                        f"{_n(need * 1e4, 2)} + {_n(hang * 1e4, 2)} cm²"))))
        if g.under:
            rows.append((g.x, Check(
                "A beam that hangs under this one", "18.3.6", UNVERIFIED,
                unit="", note=tr("{name} goes lower than it: its own "
                                 "stirrups have to come up through it",
                                 name=g.name))))


def _laid(run, rows, rods) -> None:
    """The bars of a beam on a wall: the least of the code, at each face."""
    j = run.at(run.spans[0].middle)
    steel = next((r.steel for r in rods if not r.side), "CA-50")
    least = float(_least(run, steel, True, run.height - .05)[j])
    for low, name in ((True, "Bottom steel"), (False, "Top steel")):
        rows.append((float(run.x[j]), compared(
            name, "17.3.5.2.1", _steel_at(run, rods, j, low)[0], least,
            unit="cm²", slack=1e-6)))


def _slender(run, rows) -> None:
    """A thin beam that nothing holds along its top (15.10)."""
    for span in run.spans:
        k = run.at(span.middle)
        if run.braced[k]:
            continue
        free = span.high - span.low
        b, h = float(run.width[k]), float(run.height[k])
        want = max(free / 50, .4 * h)
        name = "Width of a beam that nothing holds sideways"
        if b >= want - 1e-4:
            rows.append((span.middle, compared(name, "15.10", b, want,
                                               used=want / b)))
        else:
            # The code has it as a way to be sure, and not as the limit.
            rows.append((span.middle, Check(
                name, "15.10", UNVERIFIED, b, want, note=tr(
                    "under that width the code asks for a study of its "
                    "own"))))


def _curves(run: Run, rods, m, n, gross) -> np.ndarray:
    """The stiffness of each place under the moments ``m`` and the axial
    forces ``n`` of one combination, by the parts of its span with one sign
    (17.3.2.1.1)."""
    out = np.zeros(len(run.x))
    for span in run.spans:
        here = np.flatnonzero((run.x >= span.a - 1e-9)
                              & (run.x <= span.b + 1e-9))
        rigid, parts = [], []
        # The part pulled at its bottom, and those pulled at the top.
        signs = np.sign(m[here])
        start = 0
        for j in range(1, len(here) + 1):
            if j == len(here) or signs[j] != signs[start]:
                parts.append(here[start:j])
                start = j
        for part in parts:
            peak = part[int(np.abs(m[part]).argmax())]
            rigid.append(_stage(run, rods, peak, m, n, gross)[-1])
        # The span as one, by how long each part is (Figure 17.3).
        long = [run.x[p[-1]] - run.x[p[0]] + 1e-9 for p in parts]
        whole = sum(e * w for e, w in zip(rigid, long)) / sum(long)
        out[here] = whole
    return out


def _stage(run, rods, peak: int, m, n, gross) -> tuple:
    """Of a place: the moment that cracks it, its inertia whole and cracked,
    and its equivalent stiffness."""
    c, ratio = run.concrete, code.E_S / run.concrete.ecs
    i_all, y_all = gross
    low = m[peak] >= 0
    h, b = float(run.height[peak]), float(run.width[peak])
    flange = run.above if low else run.under
    pulled = run.under if low else run.above
    tee = (float(flange[0][peak]), float(flange[1][peak]))
    form = "rect" if not tee[1] and not pulled[1][peak] else (
        "tee" if tee[1] else "foot")
    i, y = float(i_all[peak]), float(y_all[peak])
    reach = y if low else h - y
    # What pulls it along leaves less for the moment to crack.
    pull = max(float(n[peak]), 0.0) / (b * h) * i / reach
    cracks = max(cs.cracking(c, i, reach, form, for_sag=True)
                 - pull, 0.0)
    a, deep = _steel_at(run, rods, peak, low)
    p, d2 = _steel_at(run, rods, peak, not low)
    if a <= 0:
        second = i * 1e-3             # cracked with no bar, nothing holds it
    else:
        _x, second = cs.cracked(b, h - deep, a, ratio, pressed=p,
                                d2=d2, flange=tee if tee[1] else None)
    return cracks, i, second, cs.stiffness(c, float(m[peak]), cracks, i,
                                           second)


def _steel_at(run, rods, j: int, low: bool) -> tuple:
    """The bars of a face that go by a place, and how deep they are."""
    h = run.height[j]
    there = [r for r in rods if not r.side and r.a <= run.x[j] <= r.b
             and (r.z < h / 2) == low]
    a = sum(r.area for r in there)
    if a <= 0:
        return 0.0, run.cover + .01
    return a, sum(r.area * (r.z if low else h - r.z) for r in there) / a


def _bend(run: Run, m, rigid) -> np.ndarray:
    """How far each place goes down, m, off the line through the supports of
    its span: the curvature added up twice."""
    out = np.zeros(len(run.x))
    # Out of the spans there is no stiffness, nor what goes down.
    k = np.divide(m, rigid, out=np.zeros_like(out), where=rigid > 0)
    slopes: dict = {}
    order = sorted(range(len(run.spans)),
                   key=lambda i: not run.spans[i].held)
    for i in order:
        span = run.spans[i]
        here = (run.x >= span.a - 1e-9) & (run.x <= span.b + 1e-9)
        idx = np.flatnonzero(here)
        # Of the two places at a support, the one of this span.
        if span.goes[0] and len(idx) > 1 and run.x[idx[1]] - run.x[
                idx[0]] < 1e-9:
            idx = idx[1:]
        if span.goes[1] and len(idx) > 1 and run.x[idx[-1]] - run.x[
                idx[-2]] < 1e-9:
            idx = idx[:-1]
        x = run.x[idx]
        dx = np.diff(x)
        turn = np.concatenate([[0], np.cumsum(
            (k[idx][1:] + k[idx][:-1]) / 2 * dx)])
        sag = np.concatenate([[0], np.cumsum(
            (turn[1:] + turn[:-1]) / 2 * dx)])
        if span.held:
            first = sag[-1] / (x[-1] - x[0])
            out[idx] = (x - x[0]) * first - sag
            slopes[i, 0], slopes[i, 1] = first - turn[0], first - turn[-1]
        elif span.left is not None:
            start = slopes.get((i - 1, 1), 0.0)
            out[idx] = (x - x[0]) * start - sag
        else:
            start = slopes.get((i + 1, 0), 0.0)
            out[idx] = -(x[-1] - x) * start - (
                (sag - sag[-1]) + turn[-1] * (x[-1] - x))
    return out


def _sags(run, rows, rods) -> list:
    """The sag of each span, at once and in time, against Table 13.3."""
    gross = _gross(run)
    m, names = run.service["quasi"]
    out = []
    downs, whole = [], []
    for row, n in zip(m, run.pull.get("quasi", 0 * m)):
        rigid = _curves(run, rods, row, n, gross)
        downs.append(_bend(run, row, rigid))
        whole.append(rigid)
    downs, whole = np.array(downs), np.array(whole)
    rare = run.service["rare"][0]
    felt = []
    for total, use, n in zip(rare, run.use, run.pull.get("rare", 0 * rare)):
        # What the load of use adds, with the stiffness it leaves.
        rigid = _curves(run, rods, total, n, gross)
        felt.append(_bend(run, use, rigid))
    felt = np.array(felt)
    first = np.array([_bend(run, run.own[0], r) for r in whole])
    for i, span in enumerate(run.spans):
        here = (run.x >= span.a - 1e-9) & (run.x <= span.b + 1e-9)
        idx = np.flatnonzero(here)
        long = (span.b - span.a) * (1 if span.held else 2)
        k = run.at(span.middle)
        low = run.m[:, idx].max() > 0
        p, _d = _steel_at(run, rods, k if span.held else run.at(
            span.a if span.left else span.b), not span.held)
        pressed = p / float(run.width[k] * (run.height[k] - .05))
        grows = cs.grows(float(run.how["loaded"]), pressed)
        c, j = np.unravel_index(np.abs(downs[:, idx]).argmax(),
                                (len(downs), len(idx)))
        now = float(downs[c, idx[j]])
        whole_ = now * (1 + grows)
        big = abs(whole_)
        limit = long / SEEN
        note = tr("{now} mm at once, {k} times that in time; at {x}, "
                  "{combination}", now=localized(f"{now * 1000:.1f}"),
                  k=localized(f"{1 + grows:.2f}"), x=_m(run.x[idx[j]]),
                  combination=names[c])
        lift = 0.0
        if whole_ > limit:
            # What a camber may take back, never more than l/350.
            lift = min(math.ceil((whole_ - limit) * 200) / 200,
                       long / CAMBER)
            note += "; " + tr("with a camber of {lift} mm",
                              lift=localized(f"{lift * 1000:.0f}"))
        if whole_ < 0:
            note += "; " + tr("it goes up")
        peak = int(idx[np.abs(m[c][idx]).argmax()])
        cracks, i1, i2, rigid = _stage(run, rods, peak, m[c], run.pull.get(
            "quasi", 0 * m)[c], gross)
        how = f"Ma = {_n(abs(m[c][peak]))} kNm; Mr = {_n(cracks)} kNm; " \
            f"Ic = {i1 * 1e8:.0f} cm⁴; III = {i2 * 1e8:.0f} cm⁴; " \
            f"(EI)eq = {rigid:.0f} kNm²; αf = {_n(grows, 2)}; " \
            f"a = {_n(big * 1000)} mm"
        rows.append((span.middle, compared(
            "Sag in time (l/250)", "Table 13.3", big - lift, limit, False,
            "mm", slack=1e-6, used=(big - lift) / limit, note=note,
            how=how)))
        got = float(np.abs(felt[:, idx]).max())
        rows.append((span.middle, compared(
            "Sag of the load of use (l/350)", "Table 13.3", got, long / FELT,
            False, "mm", slack=1e-6, used=got / (long / FELT))))
        if run.how["walls"]:
            after = float(np.abs(downs[:, idx] * (1 + grows) - first[
                :, idx]).max())
            most = min(long / WALLS, WALLS_MOST)
            rows.append((span.middle, compared(
                "Sag after the walls are up (l/500 and 10 mm)", "Table 13.3",
                after, most, False, "mm", slack=1e-6, used=after / most)))
        if run.steady is not None:
            _steady(run, rows, span, now)
        out.append({"span": i, "now": now, "whole": whole_, "limit": limit,
                    "camber": lift, "low": low})
    return out


def _steady(run, rows, span, now: float) -> None:
    """How fast the span swings, by how far its weight puts it down."""
    if abs(now) < 1e-6:
        return
    hertz = 1 / (2 * math.pi) * math.sqrt(9.81 / (.8 * abs(now)))
    want = max(1.2 * max((STEADY[k] for k in run.steady), default=0.0),
               LEAST_STEADY)
    rows.append((span.middle, compared(
        "How fast the floor swings", "23.3", hertz, want, unit="Hz",
        slack=1e-3, used=want / hertz)))


def _cracks(run, rows, rods) -> None:
    """The widest cracks at the face each part is pulled (17.3.3)."""
    m, names = run.service["frequent"]
    pull = np.maximum(run.pull.get("frequent", 0 * m), 0.0)
    c = run.concrete
    ratio = code.E_S / c.ecs
    i_all, y_all = _gross(run)
    limit = min(cs.WIDEST[run.exposure], run.how.get("crack") or 1.0)
    for span in run.spans:
        here = np.flatnonzero((run.x >= span.a - 1e-9)
                              & (run.x <= span.b + 1e-9))
        for low in (True, False):
            # What pulls it along counts as the moment that cracks as much.
            size = (m[:, here] if low else -m[:, here]) + pull[
                :, here] * run.height[here] / 6
            whose, j = np.unravel_index(size.argmax(), size.shape)
            whole = float(size[whose, j])
            j = int(here[j])
            n = float(pull[whose, j])
            most = whole - n * float(run.height[j]) / 6
            h, b = float(run.height[j]), float(run.width[j])
            flange, pulled = ((run.above, run.under) if low
                              else (run.under, run.above))
            tee = (float(flange[0][j]), float(flange[1][j]))
            y = float(y_all[j])
            form = "rect" if not tee[1] and not pulled[1][j] else (
                "tee" if tee[1] else "foot")
            if whole <= cs.cracking(c, float(i_all[j]), y if low else h - y,
                                   form, for_sag=False):
                continue
            there = [r for r in rods if not r.side and r.a <= run.x[j]
                     <= r.b and (r.z < h / 2) == low]
            name = "Cracks at the bottom" if low else "Cracks at the top"
            if not there:
                continue
            a, deep = _steel_at(run, rods, j, low)
            p, d2 = _steel_at(run, rods, j, not low)
            x, second = cs.cracked(b, h - deep, a, ratio, pressed=p, d2=d2,
                                   flange=tee if tee[1] else None)
            # The stress is that of the middle of the steel; what pulls it
            # along comes off the moment about it and adds up whole.
            about = most - n * (h / 2 - deep)
            stress = max(ratio * max(about, 0.0) * (h - deep - x) / second
                         + n / a if about >= 0 else 0.0,
                         (n / 2 + max(most, 0.0) / max(h - deep - d2, .05))
                         / a if about < 0 else 0.0)
            around = _around(there, b, h, low, x)
            bar = max(there, key=lambda r: cs.crack(
                r.d, r.steel, stress, around, c))
            wide = cs.crack(bar.d, bar.steel, stress, around, c)
            rows.append((float(run.x[j]), compared(
                name, "17.3.3.2", wide, limit, False, "mm", slack=1e-6,
                used=wide / limit, note=tr(
                    "at {x}, {combination}", x=_m(run.x[j]),
                    combination=names[whose]), how=(
                        f"Ms = {_n(most)} kNm; σs = {_n(stress / 1000, 0)} "
                        f"MPa; ρcr = {_n(around * 100, 2)} %; wk = "
                        f"{_n(bar.d * 1000)}/(12,5·{_n(code.BOND[bar.steel], 2)}"
                        f")·σs/Es·(≤ 3·σs/fctm; 4/ρcr + 45)"))))


def _around(there, b: float, h: float, low: bool, x: float) -> float:
    """The steel over the concrete the bars hold round them: no farther than
    7.5 diameters from the middle of each (Figure 17.4)."""
    spans = sorted((max(q.v - 7.5 * q.d, -b / 2), min(q.v + 7.5 * q.d,
                                                     b / 2)) for q in there)
    wide, end = 0.0, -math.inf
    for p, q in spans:
        wide += max(q - max(p, end), 0.0)
        end = max(end, q)
    offs = [(q.z if low else h - q.z) for q in there]
    tall = min(max(o + 7.5 * q.d for o, q in zip(offs, there)), h - x)
    return sum(q.area for q in there) / (wide * tall)


def _sideways(run, rows, rods, steel) -> None:
    """Bending across it, where no floor keeps it straight: the section with
    all its bars, both ways at once."""
    if not (np.abs(run.side) > 1e-3 * np.maximum(np.abs(run.m), 1.0)).any():
        return
    worst, where = 0.0, 0
    cuts: dict = {}
    for j in range(0, len(run.x), 4):
        if not any(h.low <= run.x[j] <= h.high for h in run.holds):
            for c in {int(np.abs(run.side[:, j]).argmax()),
                      int(np.abs(run.m[:, j]).argmax())}:
                there = tuple((round(r.v, 3), round(
                    r.z - run.height[j] / 2, 3), r.area) for r in rods
                    if r.a <= run.x[j] <= r.b)
                key = (there, run.width[j], run.height[j])
                if key not in cuts:
                    cuts[key] = cs.Cut.rectangle(
                        run.concrete, code.fyd(steel), run.width[j],
                        run.height[j], there)
                used = cuts[key].used(-run.n[c, j], run.side[c, j],
                                      run.m[c, j])
                if used > worst:
                    worst, where = used, j
    if worst:
        rows.append((float(run.x[where]), compared(
            "Bending both ways", "17.2.2", worst, 1.0, False, "", slack=1e-3,
            used=worst, note=tr("at {x}: no floor keeps it straight",
                                x=_m(run.x[where])))))


#: What the bars of the slab answer, not those of the beam.
ACROSS = "Steel of the slab across the beam"


def across_need(run) -> float:
    """The most of the steel its flange asks of the slab, m² a metre; 0 when
    it has none."""
    rows: list = []
    _flange(run, rows)
    return max((c.limit for _x, c in rows), default=0.0)


def _flange(run, rows) -> None:
    """The steel across the joint of the flange and the web (18.3.7), which
    the bars of the slab give."""
    for span in run.spans:
        k = run.at(span.middle)
        wide, thick = float(run.above[0][k]), float(run.above[1][k])
        if thick <= 0:
            continue
        here = (run.x >= span.low) & (run.x <= span.high)
        v = float(np.abs(run.v[:, here]).max())
        d = float(run.height[k]) - .05
        # One wing's part of the push that grows along the beam.
        flow = v / (.9 * d) * (wide - float(run.width[k])) / 2 / wide
        need = max(flow / code.fyd("CA-50"), 1.5e-4)
        rows.append((span.middle, Check(
            ACROSS, "18.3.7", UNVERIFIED,
            None, need, True, "cm²/m", note=tr(
                "it comes with the bars of the slab"))))


# ---- the bars of the model -----------------------------------------------------------------------

#: Stirrups nearer than this to one another are side by side, m.
BESIDE = .016


def side_rod(s: Stretch, bars, p) -> Rod:
    """A bar of a side drawn point by point, ``p`` as the piece has them,
    with the leg bent across the beam at each end."""
    x = np.array([s.x(float(u)) for u in p[:, 0]])
    a, b = float(x.min()), float(x.max())
    if x[0] > x[-1]:
        x, p = x[::-1], p[::-1]
    legs = tuple(round(float(abs(p[i, 1] - p[j, 1])), 3) if abs(
        x[i] - x[j]) < 1e-3 else 0.0 for i, j in ((0, 1), (-1, -2)))
    k = int(np.abs(p[:, 1]).argmax())
    return Rod(float(p[k, 1]) * s.way, float(p[k, 2]), a, b, legs,
               bars.diameter, bars.grade, True)


def bars_in(run: Run, sets: dict) -> tuple:
    """The rods and the stirrups the model has in the pieces of the line:
    ``sets`` are the sets of bars by the number of their piece."""
    from core.rebar_check import _lines, layout_of, stirrup_legs
    rods, hoops = [], []

    def beside() -> list:
        """The stirrups one after another, those side by side at one place."""
        out: list = []
        for h in sorted(hoops, key=lambda h: h.x):
            near = out and h.x - out[-1].x < BESIDE
            out.append(replace(h, x=out[-1].x) if near else h)
        return out
    for s in run.stretches:
        own = sets.get(s.member.id, ())
        for bars in own:
            what = layout_of(bars)
            if what in ("Longitudinal", "Sides"):
                for r in _lines(s.member, [bars]):
                    a, b = sorted((s.x(r.start), s.x(r.end)))
                    rods.append(Rod(
                        r.v * s.way, r.z, a, b, r.legs if s.way > 0
                        else r.legs[::-1], r.diameter, r.steel,
                        what == "Sides"))
            elif what == "Stirrups":
                legs, apart = stirrup_legs(s.member, bars)
                hook = (bars.set["layout"]["Stirrups"].get("hooks")
                        or {}).get("angle", 0.0)
                hoops += [Hoop(s.x(u), bars.diameter, bars.grade, n, apart,
                               hook=hook)
                          for u, n in legs.items()]
            elif what == "Drawn" and bars.set.get("partition") == "hoop":
                legs, apart = stirrup_legs(s.member, bars)
                hoops += [Hoop(s.x(u), bars.diameter, bars.grade, n, apart,
                               hook=135.0) for u, n in legs.items()]
            elif what == "Drawn" and bars.set.get("partition") == "sides":
                rods += [side_rod(s, bars, s.member.local(b.points))
                         for b in bars.bars]
            elif what == "Drawn" and bars.set.get("partition") == "clip":
                for b in bars.bars:
                    p = s.member.local(b.points)
                    for q in (p[:2], p[-2:]):
                        a, b_ = sorted(s.x(float(u)) for u in q[:, 0])
                        end = s.x(float(p[1, 0])) > (a + b_) / 2
                        leg = code.hook_leg(bars.grade, bars.diameter)
                        rods.append(Rod(
                            float(q[:, 1].mean()) * s.way, float(
                                q[:, 2].mean()), a, b_, (0.0, leg) if end
                            else (leg, 0.0), bars.diameter, bars.grade))
    return rods, beside()


def by_piece(verdict: Verdict) -> dict:
    """``{piece: checks}``, those of each piece at the worst of its
    places."""
    out: dict = {}
    for x, check in verdict.rows:
        n = verdict.run.stretch(x).member.id
        kept = out.setdefault(n, {})
        key = (check.name, check.clause)
        was = kept.get(key)
        order = (FAIL, UNVERIFIED, PASS)
        if was is None or (order.index(check.result), -(
                check.used or 0)) < (order.index(was.result), -(
                    was.used or 0)):
            kept[key] = check
    for s in verdict.run.stretches:
        out.setdefault(s.member.id, {})
    return {n: list(rows.values()) for n, rows in out.items()}
