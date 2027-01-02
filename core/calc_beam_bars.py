# SPDX-License-Identifier: GPL-3.0-or-later
"""The bars a line of beams is given: those that run from support to support at
the corners of the stirrups, those that reinforce where the forces ask for
more, in layers and cut where they are not needed any more, the stirrups by
stretches, closer where another beam hangs, and the bars of the sides.

What it proposes is always held against the forces by
:func:`core.calc_beams.verify`, the one that also looks at the bars in the
model: nothing is offered that does not pass there, or it says what fails."""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field, replace

import numpy as np

from core import calc_beams as beams
from core import concrete_strength as cs
from core import nbr6118 as code
from core.calc_beams import Hoop, Rod, Run, Verdict
from core.calc_checks import compared
from core.i18n import tr
from core.units import localized

#: The distances between stirrups the work measures, m.
SPACINGS = (.05, .06, .07, .08, .09, .10, .12, .15, .18, .20, .25, .30)
#: Lengths go by this, m, and bars nearer than it to a support go into it.
ROUND = .05
#: Top bars of two supports with less than this between them are one, m.
NEARLY = .60
#: Hours of a steel fixer for a kilogram, by the diameter: cut, bent and put
#: in place (CBIC 2017, Tables 36 and 37).
HOURS = {.0042: .34, .005: .308, .006: .27, .0063: .257, .007: .24,
         .008: .209, .0095: .165, .010: .157, .0125: .107, .016: .041,
         .020: .025, .025: .012, .032: .012, .040: .012}
#: With no prices, what an hour of work is worth, in kilograms of steel, and
#: what each different bar, and each set in a further layer, puts on: only to
#: choose which of the bars that pass is put first.
HOUR_KG, MARK_KG = 4.0, .5
STEEL = 7850.0


@dataclass
class Bars:
    """A set of equal bars along the line, as they are placed."""

    #: ``low``, ``high``, ``sides``, or ``clip``: bars bent like a U, lying,
    #: that hold what is pulled into an end support (18.3.2.4).
    face: str
    steel: str
    d: float
    count: int
    a: float
    b: float
    legs: tuple = (0.0, 0.0)
    layer: int = 0
    #: Where each stands across the beam; none: spread over it.
    across: tuple = ()
    #: Whether it goes from end to end, or reinforces.
    base: bool = True

    @property
    def length(self) -> float:
        return (self.b - self.a) * (2 if self.face == "clip" else 1) + sum(
            self.legs)

    @property
    def kg(self) -> float:
        return self.count * (2 if self.face == "sides" else 1) * self.length \
            * code.area(self.d) * STEEL


@dataclass
class Loops:
    """Stirrups at one distance along a stretch."""

    steel: str
    d: float
    legs: int
    spacing: float
    a: float
    b: float
    #: The steel of one of them, m.
    length: float = 0.0
    #: How many stand side by side at each place.
    group: int = 1

    @property
    def count(self) -> int:
        return int(math.floor((self.b - self.a) / self.spacing + 1e-6)) + 1

    @property
    def kg(self) -> float:
        return self.count * self.group * self.length * code.area(
            self.d) * STEEL


#: The lattice girders sold, by the name their makers give them: the height,
#: and the diameters of the top chord, of the diagonals and of the two bottom
#: chords, which the name itself says (TR 8 644: 8 cm, 6, 4.2 and 4.2 mm).
#: Their diagonals come every 20 cm and the bottom chords stand 9 cm apart.
GIRDERS = {
    "TR 12645": (.12, .006, .0042, .005), "TR 16745": (.16, .007, .0042, .005),
    "TR 20745": (.20, .007, .0042, .005), "TR 25856": (.25, .008, .005, .006),
    "TR 30856": (.30, .008, .005, .006)}
PITCH, CHORDS = .20, .09


@dataclass
class Lattice:
    """Lattice girders along the line in place of its stirrups."""

    name: str
    count: int
    a: float
    b: float

    @property
    def sizes(self) -> tuple:
        return GIRDERS[self.name]

    @property
    def lean(self) -> float:
        return math.degrees(math.atan2(self.sizes[0], PITCH / 2))

    @property
    def kg(self) -> float:
        high, top, web, low = self.sizes
        long = self.b - self.a
        diagonal = 2 * math.hypot(high, PITCH / 2, CHORDS / 2) / PITCH
        return self.count * long * STEEL * (code.area(top) + 2 * code.area(
            low) + 2 * diagonal * code.area(web))


@dataclass
class Design:
    """The bars of a line and what was found of them."""

    bars: list
    loops: list
    lattice: Lattice | None = None
    verdict: Verdict | None = None
    notes: list = field(default_factory=list)
    #: The ties that hold the bars that no stirrup does: ``(x, v, from, to)``
    #: of each, and its diameter.
    ties: list = field(default_factory=list)
    tie: float = .005
    #: Of a beam with a ledge, its bars (:class:`core.ledge.Bars`) and what
    #: they weigh.
    ledge: object = None
    ledge_kg: float = 0.0

    @property
    def kg(self) -> float:
        return self.ledge_kg + sum(b.kg for b in (
            *self.bars, *self.loops)) + (
            self.lattice.kg if self.lattice else 0.0) + sum(
                z1 - z0 + 2 * code.stirrup_tail(self.tie, 135)
                for _x, _v, z0, z1 in self.ties) * code.area(
                    self.tie) * STEEL

    @property
    def t(self) -> float:
        """How thick what goes round the main bars is."""
        return max(q.d for q in self.loops) if self.loops else 0.0 \
            if self.lattice else .005

    @property
    def hours(self) -> float:
        return sum(b.kg * HOURS.get(round(b.d, 4), .1)
                   for b in (*self.bars, *self.loops))

    @property
    def marks(self) -> int:
        """How many different bars there are to cut."""
        return len({(b.steel, b.d, round(b.length, 2)) for b in self.bars}
                   | {(k.steel, k.d, k.legs) for k in self.loops})

    @property
    def sizes(self) -> set:
        return {b.d for b in self.bars if b.face in ("low", "high")}

    def cost(self, prices: dict | None = None) -> float:
        """What it costs, by the prices of the user, or in kilograms."""
        p = prices or {}
        steel = p.get("steel") or 1.0
        hour = p.get("labour") if p.get("steel") else None
        more = MARK_KG * (self.marks + 2 * len(self.sizes) + sum(
            2 * b.layer for b in self.bars))
        return (self.kg + more) * steel + self.hours * (
            hour or HOUR_KG * steel)


# ---- where bars stand --------------------------------------------------------------------------

def _most(rows, size: float) -> int:
    """How many the criteria let for that size: ``[[how many, up to]]``."""
    fits = [(upto, many) for many, upto in rows if size <= upto + 1e-6]
    return int(min(fits)[1]) if fits else 99


def per_layer(run: Run, width: float, t: float, d: float, top: bool) -> int:
    """How many bars of ``d`` go side by side (18.3.2.2), leaving room for
    the needle at the top."""
    room = width - 2 * (run.cover + t)
    gap = max(code.clear_between(d, run.aggregate), run.rules["gap"])
    many = int(math.floor((room + gap) / (d + gap) + 1e-6))
    if top:
        while many > 2 and (room - many * d) / (many - 1) < run.rules[
                "needle"] - 1e-6:
            many -= 1
    return max(min(many, _most(run.rules["row"], width)), 0)


def _between_them(run: Run, width: float, t: float, d: float, base: float,
                  inner: int, top: bool) -> int:
    """How many bars of ``d`` go between ``inner`` ones of ``base`` that stand
    over the width, as many in each gap as leave the clear distance."""
    thick = max(d, base)
    gap = max(code.clear_between(thick, run.aggregate), run.rules["gap"],
              run.rules["needle"] if top else 0.0)
    gaps = max(inner, 2) - 1
    wide = (width - 2 * (run.cover + t) - thick) / gaps - base
    return gaps * max(int((wide - gap) / (d + gap) + 1e-6), 0)


def spots(run: Run, width: float, t: float, d: float, many: int,
          inner: int = 0) -> tuple:
    """Where ``many`` bars stand across: over the whole width, or between
    the ``inner`` ones, two or more, that are there from corner to corner."""
    half = width / 2 - run.cover - t - d / 2
    if inner:
        gaps = max(int(inner), 2) - 1
        # As many in each gap, those left over in the middle ones.
        rank = sorted(range(gaps), key=lambda g: abs(g - (gaps - 1) / 2))
        each = [many // gaps + (rank.index(g) < many % gaps)
                for g in range(gaps)]
        wide = 2 * half / gaps
        return tuple(round(-half + wide * (g + (k + 1) / (n + 1)), 4)
                     for g, n in enumerate(each) for k in range(n))
    if many == 1:
        return (0.0,)
    return tuple(round(-half + 2 * half * k / (many - 1), 4)
                 for k in range(many))


def along(bars, face: str, x: float) -> int:
    """How many bars of the first layer of a face go from end to end at a
    place: the others stand between them."""
    return max((b.count for b in bars if b.face == face and b.base
                and not b.layer and b.a <= x <= b.b), default=0)


def height_of(run: Run, t: float, d: float, layer: int) -> float:
    """How deep a layer is, as the engine places it."""
    return run.cover + t + d / 2 + layer * (d + max(d, .02))


def rods_of(run: Run, bars, t: float) -> list[Rod]:
    """The bars one by one."""
    out = []
    for s in bars:
        k = run.at((s.a + s.b) / 2)
        w, h = float(run.width[k]), float(run.height[k])
        if s.face == "sides":
            low = run.cover + t + s.d / 2
            high = h - low
            g = run.stretch((s.a + s.b) / 2).member.ledge \
                if run.ledge is not None else None
            if run.ledge is not None:     # over the ledge, where it is
                low, high = g.deep if g else 0.0, h
            for j in range(s.count):
                z = low + (high - low) * (j + 1) / (s.count + 1)
                for side in (-1, 1):
                    out.append(Rod(side * (w / 2 - run.cover - t - s.d / 2),
                                   z, s.a, s.b, s.legs, s.d, s.steel, True))
            continue
        if s.face == "clip":
            # Each has two legs, over the bottom bars.
            end = clip_end(run, s)
            leg = code.hook_leg(s.steel, s.d)
            for j, v in itertools.product(range(s.count), clip_legs(
                    run, w, t, s.d)):
                out.append(Rod(v, clip_height(run, bars, s, t, j), s.a, s.b, (
                    0.0, leg) if end else (leg, 0.0), s.d, s.steel))
            continue
        deep = height_of(run, t, s.d, s.layer)
        for v in s.across or spots(run, w, t, s.d, s.count):
            out.append(Rod(v, deep if s.face == "low" else h - deep, s.a, s.b,
                           s.legs, s.d, s.steel))
    return out


def clip_end(run: Run, s: Bars) -> int:
    """Which end of the line a clip is at: 1 for the last one."""
    return int((s.a + s.b) / 2 > float(run.x[-1]) / 2)


def clip_legs(run: Run, w: float, t: float, d: float) -> tuple:
    half = w / 2 - run.cover - t - d / 2
    return -half, half


def clip_height(run: Run, bars, s: Bars, t: float, k: int) -> float:
    """How high the clip ``k`` of ``s`` lies, over the last layer of the
    bottom there."""
    under = [height_of(run, t, b.d, b.layer) + b.d / 2 for b in bars
             if b.face == "low" and b.a < s.b and b.b > s.a]
    gap = max(.02, s.d, .5 * run.aggregate, *(
        b.d for b in bars if b.face == "low"))
    return max(under, default=run.cover + t) + gap + s.d / 2 + k * (
        s.d + max(s.d, .03))


def reach_of(run: Run) -> tuple:
    """Where girders begin and end: a whole number of steps, centred between
    the first support and the last."""
    a, b = run.spans[0].low, run.spans[-1].high
    many = int((b - a - .02) / PITCH + 1e-6)
    middle = (a + b) / 2
    return round(middle - many * PITCH / 2, 4), round(
        middle + many * PITCH / 2, 4)


def clear_chords(run: Run, d: Design) -> None:
    """The bars moved aside of the chords of the girders, as far from one
    another as the width lets them."""
    chords = [v + s * CHORDS / 2 for v in lattice_across(run, d.lattice)
              for s in (-1, 1)]
    for b in d.bars:
        if b.face == "sides" or b.layer:
            continue
        there = list(chords if b.face == "low" else lattice_across(
            run, d.lattice))
        room = float(run.width[run.at((b.a + b.b) / 2)]) / 2 - run.cover \
            - b.d / 2
        places = np.linspace(-room, room, max(int(room / .0025), 3))
        out: list = []
        for _k in range(b.count):         # each where it is the clearest
            off = np.min([np.abs(places - v) for v in there], 0)
            best = float(places[int(off.argmax())])
            out.append(round(best, 4))
            there.append(best)
        b.across = tuple(sorted(out))


def lattice_across(run: Run, lattice: Lattice) -> list:
    """Where the girders stand across the beam."""
    w = float(run.width[run.at((lattice.a + lattice.b) / 2)])
    room = w / 2 - run.cover - CHORDS / 2
    n = lattice.count
    return [0.0] if n == 1 else [round(-room + 2 * room * k / (n - 1), 4)
                                 for k in range(n)]


def lattice_rods(run: Run, lattice: Lattice) -> list[Rod]:
    """The chords of the girders, which work with the bars."""
    high, top, _web, low = lattice.sizes
    z = run.cover + low / 2
    out = []
    for v in lattice_across(run, lattice):
        out += [Rod(v + s * CHORDS / 2, z, lattice.a, lattice.b, (0, 0), low,
                    "CA-60") for s in (-1, 1)]
        out.append(Rod(v, z + high, lattice.a, lattice.b, (0, 0), top,
                       "CA-60"))
    return out


def lattice_hoops(run: Run, lattice: Lattice) -> list[Hoop]:
    """Its diagonals that are pulled, two for each girder every pitch."""
    across = lattice_across(run, lattice)
    apart = max([CHORDS / 2, *(b - a for a, b in zip(across, across[1:]))])
    many = int((lattice.b - lattice.a) / PITCH + 1e-6)
    return [Hoop(lattice.a + PITCH * (k + .5), lattice.sizes[2], "CA-60",
                 2 * lattice.count, apart, lattice.lean)
            for k in range(many)]


def judge(run: Run, d: Design) -> Verdict:
    """What the bars of a design are worth."""
    rods, hoops = rods_of(run, d.bars, d.t), hoops_of(run, d.loops)
    if d.lattice:
        rods += lattice_rods(run, d.lattice)
        hoops += lattice_hoops(run, d.lattice)
    got = beams.verify(run, rods, sorted(hoops, key=lambda h: h.x), d.ledge)
    if d.lattice and not d.loops:
        x = (d.lattice.a + d.lattice.b) / 2
        # Its top chord is level with the bars of the other face.
        h = float(run.height[run.at(x)])
        gap = h - run.cover - (run.cover + d.lattice.sizes[3]
                               + d.lattice.sizes[0])
        got.rows.append((x, compared(
            "The girder reaches the top of the beam", "18.3.3.2", gap, max(
                (b.d for b in d.bars if b.face == "high"), default=0.0),
            False, slack=1e-6)))
        got.rows += _beside_chords(run, d, x)
    got.rows += _too_near(run, rods)
    d.verdict = got
    return got


def _too_near(run: Run, rods) -> list:
    """The bars that leave less than the clear distance between them, side by
    side or one over the other (18.3.2.2). Those that only lap may touch."""
    rows = [r for r in rods if not r.side]
    if len(rows) < 2:
        return []
    v, z, a, b, d = np.array([(r.v, r.z, r.a, r.b, r.d) for r in rows]).T
    i, j = np.triu_indices(len(rows), 1)
    over = np.minimum(b[i], b[j]) - np.maximum(a[i], a[j])
    beside = over > .6 * np.minimum(b[i] - a[i], b[j] - a[j])
    dv, dz, half = abs(v[i] - v[j]), abs(z[i] - z[j]), (d[i] + d[j]) / 2
    thick = np.maximum(d[i], d[j])
    level = beside & (dz < half)
    stacked = beside & ~level & (dv < half)
    out = []
    for on, clear, want in (
            (level, dv - half, np.maximum(np.maximum(.02, thick),
                                          1.2 * run.aggregate)),
            (stacked, dz - half, np.maximum(np.maximum(.02, thick),
                                            .5 * run.aggregate))):
        bad = np.flatnonzero(on & (clear < want - 1.5e-3))
        if len(bad):
            k = bad[int((clear - want)[bad].argmin())]
            out.append((float(max(a[i[k]], a[j[k]])), compared(
                "Clear distance between bars", "18.3.2.2", float(max(
                    clear[k], 0.0)), float(want[k]))))
    return out


def _beside_chords(run: Run, d: Design, x: float) -> list:
    """The clear distance between the bars and the chords of the girders."""
    chords = lattice_rods(run, d.lattice)
    worst = None
    for r in rods_of(run, d.bars, d.t):
        if r.side:
            continue
        for q in chords:
            if abs(q.z - r.z) > (q.d + r.d) / 2 + .005:
                continue
            clear = abs(q.v - r.v) - (q.d + r.d) / 2
            want = code.clear_between(max(q.d, r.d), run.aggregate)
            if worst is None or clear - want < worst[0] - worst[1]:
                worst = clear, want
    return [] if worst is None else [(x, compared(
        "Clear distance between bars", "18.3.2.2", *worst))]


def hoops_of(run: Run, loops) -> list[Hoop]:
    out = []
    for s in loops:
        # The engine centres them in their stretch.
        over = (s.b - s.a) - (s.count - 1) * s.spacing
        for j in range(s.count):
            x = s.a + over / 2 + j * s.spacing
            w = float(run.width[run.at(x)])
            out += [Hoop(x, s.d, s.steel, s.legs, (
                w - 2 * run.cover - s.d) / (s.legs - 1), hook=run.hook)
                    ] * s.group
    return sorted(out, key=lambda h: h.x)


# ---- the base bars ------------------------------------------------------------------------------

def _tip(run: Run, end: int, d: float, top: bool, steel: str) -> tuple:
    """Where a bar ends at an end of the line, and its leg there."""
    span = run.spans[-1 if end else 0]
    hold = span.right if end else span.left
    way = 1 if end else -1
    j = run.at(span.high if end else span.low)
    h = float(run.height[j])
    most = h - 2 * run.cover - .02
    leg = min(max(code.hook_leg(steel, d), .10, run.rules[
        "top" if top else "low"]), most)
    if hold is None or hold.kind == "other":
        edge = span.high if end else span.low
        if top and hold is None and beams.tip_load(run, span) is not None:
            leg = _up(min(code.basic_anchorage(run.concrete, steel, d, False),
                          most))
        return edge - way * (run.cover + d / 2), leg if top else 0.0
    far = (hold.within or (hold.low, hold.high))[1 if end else 0]
    x = far - way * (run.cover + d / 2)
    wide = run.rules["inside"]
    if wide and hold.kind == "column" and hold.high - hold.low > wide + 1e-6:
        # Held straight from the near face, when there is room for it.
        face = span.high if end else span.low
        lb = max(code.basic_anchorage(run.concrete, steel, d, code.good_bond(
            h, h - .05) if top else True), .10, run.rules["hold"])
        if (x - face) * way >= _up(lb):
            return face + way * _up(lb), 0.0
    if top and hold.kind == "column":
        # Bent in the corner, it is held along its curve and its leg
        # (18.2.2, 9.4.2.4).
        into = max((x - (span.high if end else span.low)) * way, 0.0)
        bend = min((beams.CURVED[steel] + 1) * d / 2, into)
        leg = max(code.hook_leg(steel, d), .10, run.rules["top"],
                  code.basic_anchorage(run.concrete, steel, d, False)
                  + .43 * bend - into)
    if not top and not run.rules["bend"]:
        # Straight where it is held without a bend (18.3.2.4.1).
        face = span.high if end else span.low
        lb = code.basic_anchorage(run.concrete, steel, d, True)
        if (x - face) * way >= max(lb, .10) - 5e-3:
            return x, 0.0
    if top and run.rules["down"]:
        leg = max(leg, min(most, run.rules["down"]))
    return x, _up(leg)


def _up(value: float, step: float = ROUND) -> float:
    return round(math.ceil(value / step - 1e-6) * step, 4)


def _pieces(a: float, b: float, lap: float, stock: float, places) -> list:
    """A bar from ``a`` to ``b`` in pieces no longer than what is sold,
    lapped at the ``places`` that suit."""
    out = []
    while b - a > stock + 1e-6:
        fits = [p for p in places if a + 1.0 < p <= a + stock - lap / 2]
        cut = max(fits) if fits else a + stock - lap / 2
        out.append((a, cut + lap / 2))
        a = cut - lap / 2
    return [*out, (a, b)]


def _hangers(run: Run, steel, d, stock, many: int = 2) -> list[Bars]:
    """The bars along the top, from end to end: two, or more."""
    a, leg_a = _tip(run, 0, d, True, steel)
    b, leg_b = _tip(run, 1, d, True, steel)
    h = float(run.height.min())
    lb = code.basic_anchorage(run.concrete, steel, d, code.good_bond(
        h, h - .05))
    lap = _up(code.tension_lap(lb, d, 1.0))
    # Where the section steps, each side has its own.
    steps = []
    for p, q in zip(run.stretches, run.stretches[1:]):
        m, o = p.member, q.member
        if abs(m.width - o.width) > .005 or abs(
                m.at[2] + m.height - o.at[2] - o.height) > .005 and not (
                    m.rise or o.rise):
            steps.append((p.ends[1] + q.ends[0]) / 2)
    out, start, leg = [], a, leg_a
    for x in (*sorted(steps), None):
        last = x is None
        far = b if last else x + max(lb, .30)
        parts = _pieces(start, far, lap, stock - .40, [
            s.middle for s in run.spans])
        for k, (p, q) in enumerate(parts):
            out.append(Bars("high", steel, d, many, round(p, 3), round(q, 3), (
                leg if k == 0 else 0.0,
                leg_b if last and k == len(parts) - 1 else 0.0)))
        if not last:
            start, leg = x - max(lb, .30), 0.0
    return out


def _between(run: Run, tops, steel, d, stock) -> list[Bars]:
    """The two bars that only hold the stirrups, between those over the
    supports and a little beside them."""
    a, leg_a = _tip(run, 0, d, True, steel)
    b, leg_b = _tip(run, 1, d, True, steel)
    over, least = run.rules["overlap"], run.rules["shortest"]
    there = sorted((o.a, o.b) for o in tops if not o.layer)
    out, x = [], a
    for p, q in [*there, (None, None)]:
        last = p is None
        to = b if last else p
        if to - x > .05 or not there:
            low = a if x <= a + 1e-6 else x - over
            high = b if last else to + over
            if high - low < least:        # no shorter than is worth it
                more = (least - (high - low)) / 2
                low, high = max(a, low - more), min(b, high + more)
            lb = code.basic_anchorage(run.concrete, steel, d, False)
            for u, v in _pieces(low, high, _up(code.tension_lap(lb, d, 1.0)),
                                stock - .40, [s.middle for s in run.spans]):
                out.append(Bars("high", steel, d, 2, round(u, 3), round(
                    v, 3), (leg_a if u <= a + 1e-6 else 0.0, leg_b
                            if v >= b - 1e-6 else 0.0)))
        if not last:
            x = max(x, q)
            if x >= b - .05:
                break
    return out


def _stepped(run: Run) -> bool:
    """Whether the section changes along the line."""
    return any(not _same_bottom(run, p.ends[1], q.ends[0]) for p, q in zip(
        run.stretches, run.stretches[1:]))


def _share(run: Run, need, where, part: float, d: float, per: int) -> int:
    """How many bars from end to end are that part of what is asked for."""
    most = float(need[where].max()) if where.any() else 0.0
    return min(max(2, math.ceil(part * most / code.area(d) - 1e-3)), max(
        per, 2))


def _bottoms(run: Run, steel, d, pushed, stock, want, t) -> list[Bars]:
    """The bars along the bottom of each span: two, or the part of its steel
    the criteria say. Where a moment may pull the bottom over a support they
    lap there (18.3.2.4.1)."""
    out = []
    lb = code.basic_anchorage(run.concrete, steel, d, True)
    for span in run.spans:
        ends, legs = [], []
        for end, (hold, goes) in enumerate(zip((span.left, span.right),
                                               span.goes)):
            way = 1 if end else -1
            if not goes:
                x, leg = _tip(run, end, d, False, steel)
            else:
                face = span.high if end else span.low
                x, leg = hold.x + way * .05, 0.0
                if abs(x - face) < 10 * d:
                    x = face + way * 10 * d
                if pushed(hold):
                    x = max(x * way, (hold.x + way * _up(code.tension_lap(
                        lb, d, 1.0)) / 2) * way) * way
            ends.append(x)
            legs.append(leg)
        many = 2
        if run.rules["part_low"]:
            many = _share(run, want.low_far, (run.x >= span.a) & (
                run.x <= span.b), run.rules["part_low"], d, per_layer(
                    run, float(run.width[run.at(span.middle)]), t, d, False))
        out.append(Bars("low", steel, d, many, round(ends[0], 3), round(
            ends[1], 3), tuple(legs)))
    return _one(run, out, stock)


def _one(run: Run, bars, stock: float) -> list[Bars]:
    """The bars of spans side by side as one, while it is no longer than what
    is sold and the bottom of the beam goes on."""
    out: list = []
    for b in bars:
        last = out[-1] if out else None
        if last is not None and last.count == b.count and b.b - last.a \
                + last.legs[0] + b.legs[1] <= stock + 1e-6 and _same_bottom(run, b.a, last.b):
            last.b, last.legs = b.b, (last.legs[0], b.legs[1])
        else:
            out.append(b)
    return out


def _same_bottom(run: Run, p: float, q: float) -> bool:
    """Whether the section is one between two places."""
    a, b = (run.stretch(x).member for x in (min(p, q) - .30,
                                            max(p, q) + .30))
    return a is b or not (a.rise or b.rise) and abs(
        a.width - b.width) < .005 and abs(a.at[2] - b.at[2]) < .005 and abs(
            a.height - b.height) < .005


# ---- what reinforces them ------------------------------------------------------------------------

def _more(run: Run, need, have, where, steel, d, per: int, first: int,
          width: float, t: float, top: bool, reach, base: int = 2
          ) -> list | None:
    """The bars of ``d`` that make up ``need`` in the part ``where`` of the
    line, over what the base bars give: by layers, the inner ones shorter.
    ``reach`` are the ends of the line a bar may not pass; ``base``, how many
    there are from end to end."""
    lack = np.where(where, need - have, 0.0)
    if lack.max() <= 1e-7:
        return []
    area = code.area(d)
    many = max(int(math.ceil(lack.max() / area - 1e-3)), 0 if base else 2)
    rows = []                             # how many in each layer
    room, layer = first, 0
    most = min(_most(run.rules["layers"], float(run.height[
        np.flatnonzero(where)[0]])), 5)
    while many > 0:
        if layer >= most:
            return None
        here = min(many, room)
        if here:
            rows.append((layer, here))
        many -= here
        layer, room = layer + 1, per
        if per < 2:
            return None
    if layer > 1 and rows and rows[-1][1] == 1 and per >= 2 and \
            rows[-1][0] > 0:
        rows[-1] = (rows[-1][0], 2)       # one alone does not hang
    k = np.flatnonzero(where)
    h = float(run.height[k[0]])
    out, given = [], have.copy()
    for layer, count in rows:
        deep = height_of(run, t, d, layer)
        lb = max(code.basic_anchorage(run.concrete, steel, d, code.good_bond(
            h, h - deep if top else deep)), run.rules["hold"])
        # Where the ones before are not enough, and the whole of these is
        # needed.
        off = np.flatnonzero(where & (need > given + 1e-7))
        if not len(off):
            off = k[[int(lack[k].argmax())]]
        full = np.flatnonzero(where & (need > given + .97 * count * area))
        if not len(full):
            full = off
        a = min(run.x[off[0]] - 10 * d, run.x[full[0]] - lb)
        b = max(run.x[off[-1]] + 10 * d, run.x[full[-1]] + lb)
        for _k in range(60):
            grow = np.clip(np.minimum(run.x - a, b - run.x) - 10 * d, 0,
                           lb - 10 * d) / (lb - 10 * d)
            bare = where & (need > given + grow * min(
                count * area, 1e9) + 1e-6) & (grow < 1)
            left = bare & (run.x < (run.x[off[0]] + run.x[off[-1]]) / 2)
            if not bare.any():
                break
            a -= ROUND * bool(left.any())
            b += ROUND * bool((bare & ~left).any())
        ends = [0.0, 0.0]
        for end, (lim, leg, near) in enumerate(reach):
            x = b if end else a
            way = 1 if end else -1
            if lim is not None and (near - x) * way < ROUND:
                x, ends[end] = lim, leg
                if end:
                    b = x
                else:
                    a = x
        if not any(ends):
            b = a + _up(b - a)
        elif ends[0] and not ends[1]:
            b = a + _up(b - a)
        elif ends[1] and not ends[0]:
            a = b - _up(b - a)
        # Nearly as long as the ones before, they are as long.
        if out and abs(out[-1].a - a) < .16 and abs(out[-1].b - b) < .16:
            a, b, ends = out[-1].a, out[-1].b, list(out[-1].legs)
        across = spots(run, width, t, d, count, base if layer == 0 else 0)
        out.append(Bars("high" if top else "low", steel, d, count, round(
            float(a), 3), round(float(b), 3), tuple(ends), layer, across,
            False))
        given = given + count * area * np.clip(
            (np.minimum(np.where(ends[0], np.inf, run.x - a), np.where(
                ends[1], np.inf, b - run.x)) - 10 * d) / (lb - 10 * d), 0, 1)
    return out


def _reinforced(run: Run, want, base, hoop, steel, d, d_base, top: bool,
                stock: float) -> list | None:
    """The bars of ``d`` over the base ones of a face."""
    t = hoop[1]
    need = want.high_far if top else want.low_far
    have = beams.worth(run, rods_of(run, base, t), not top)
    out: list = []
    past = beams.at_ends(run)
    if top:
        zones = beams.zones(run)
    else:
        zones = [(s.a, s.b) for s in run.spans]
    for p, q in zones:
        where = (run.x >= p - 1e-9) & (run.x <= q + 1e-9) & ~past
        if not where.any() or need[where].max() <= beams.NOTHING or (
                need - have)[where].max() <= 1e-7:
            continue
        k = np.flatnonzero(where)
        peak = k[int((need - have)[k].argmax())]
        width = float(run.width[peak])
        thick = max(d, d_base)
        per = per_layer(run, width, t, d, top)
        there = along(base, "high" if top else "low", float(run.x[peak]))
        first = min(per_layer(run, width, t, thick, top) - there,
                    _between_them(run, width, t, d, d_base, there, top)) \
            if there else per_layer(run, width, t, thick, top)
        reach = []
        for end in (0, 1):
            edge = float(run.x[-1 if end else 0])
            span = run.spans[-1 if end else 0]
            near = q if end else p
            if near >= edge - 1e-6 if end else near <= edge + 1e-6:
                x, leg = _tip(run, end, d, top, steel)
                face = (span.high if end else span.low)
                reach.append((x, leg, face))
            else:
                hold = None
                if not top:
                    hold = next((h for h in run.holds if abs(
                        h.x - near) < 1e-6), None)
                if hold is not None:
                    way = 1 if end else -1
                    reach.append((hold.x + way * .05, 1e-9, (
                        hold.low if end else hold.high)))
                else:
                    reach.append((None, 0.0, 0.0))
        got = _more(run, need, have, where, steel, d, per, max(first, 0),
                    width, t, top, reach, there)
        if got is None:
            return None
        for b in got:
            b.legs = tuple(0.0 if leg < 1e-6 else leg for leg in b.legs)
            _as_long(run, b, top)
            # Those that nearly meet the ones of the support before are one.
            far = max(NEARLY, (1 - run.rules["join"]) * next((
                s.high - s.low for s in run.spans if s.low <= b.a <= s.high),
                0.0) if run.rules["join"] else 0.0)
            last = next((o for o in out if top and o.layer == b.layer
                         and b.a - o.b < far and not o.legs[1]
                         and not b.legs[0]), None)
            if last is not None and b.b - last.a + last.legs[0] + b.legs[
                    1] <= stock:
                last.b, last.legs = b.b, (last.legs[0], b.legs[1])
                last.count = max(last.count, b.count)
                last.across = spots(run, width, t, d, last.count, 0
                                    if last.layer else there)
            else:
                out.append(b)
    if top and run.rules["alike"]:
        _alike_ends(run, out)
    if not top and run.rules["centred"]:
        for b in out:
            span = next((s for s in run.spans if s.a <= (b.a + b.b) / 2
                         <= s.b), None)
            if span is not None and not any(b.legs):
                half = min(max(span.middle - b.a, b.b - span.middle),
                           (span.b - span.a) / 2)
                b.a, b.b = (round(span.middle + k * half, 3)
                            for k in (-1, 1))
    return out


def _as_long(run: Run, b: Bars, top: bool) -> None:
    """A reinforcing bar no shorter than the parts of the span the criteria
    say, and alike at both sides of an inner support."""
    rules, k = run.rules, b.layer
    if not top:
        part = rules["under"][min(k, 1)]
        span = next((s for s in run.spans if s.a <= (b.a + b.b) / 2 <= s.b),
                    None)
        if part and span is not None and not any(b.legs):
            more = (part * (span.high - span.low) - (b.b - b.a)) / 2
            if more > 0:
                b.a = round(max(b.a - more, min(span.low, b.a)), 3)
                b.b = round(min(b.b + more, max(span.high, b.b)), 3)
        return
    part = rules["past"][min(k, 2)]
    before = next((s for s in run.spans if s.low <= b.a <= s.high), None)
    after = next((s for s in run.spans if s.low <= b.b <= s.high), None)
    if before is after:                   # from end to end of one, or a tip
        before = None if b.legs[0] or b.a < run.spans[0].low else before
        after = None if b.legs[1] or b.b > run.spans[-1].high else after
        if before is after:
            return
    goes = [before.high - b.a if before and not b.legs[0] else None,
            b.b - after.low if after and not b.legs[1] else None]
    if part:
        goes = [g if g is None else max(g, _up(part * (s.high - s.low)))
                for g, s in zip(goes, (before, after))]
    if None not in goes and min(goes) >= (1 - rules["over"]) * max(goes):
        goes = [max(goes)] * 2
    if goes[0] is not None:
        b.a = round(max(before.high - goes[0], before.low), 3)
    if goes[1] is not None:
        b.b = round(min(after.low + goes[1], after.high), 3)


def _whole(run: Run, bars, stock: float) -> None:
    """Each bar, with its legs, a whole number of steps long: it grows by the
    ends that are free in a span."""
    step = run.rules["step"]
    if not step:
        return
    for b in bars:
        long = b.b - b.a + sum(b.legs)
        more = _up(long, step) - long
        free = [not b.legs[0] and b.a > run.spans[0].low + 1e-6,
                not b.legs[1] and b.b < run.spans[-1].high - 1e-6]
        if more < 1e-4 or not any(free) or long + more > stock + 1e-6:
            continue
        b.a = round(b.a - free[0] * more / sum(free), 4)
        b.b = round(b.b + free[1] * more / sum(free), 4)


def _alike_ends(run: Run, tops) -> None:
    """The top bars of a single span the same at its two ends, when those of
    one are not much fewer than those of the other."""
    if len(run.spans) != 1:
        return
    a, b = float(run.x[0]), float(run.x[-1])
    span = run.spans[0]
    ends = [[o for o in tops if (o.a + o.b > a + b) == bool(k)
             and not (o.a < run.spans[0].middle < o.b and all(o.legs))]
            for k in (0, 1)]
    steel = [sum(o.count * code.area(o.d) for o in some) for some in ends]
    big = int(steel[1] > steel[0])
    if not all(steel) or steel[big] - steel[1 - big] > run.rules[
            "alike"] * steel[big] + 1e-9:
        return
    for o in ends[1 - big]:
        tops.remove(o)
    # As far into the span from the face, and held by what is at that end.
    for o in ends[big]:
        into = span.high - o.a if big else o.b - span.low
        x, leg = _tip(run, 1 - big, o.d, True, o.steel)
        if not o.legs[big]:
            x, leg = (span.low + span.high - o.b, 0.0) if big else (
                span.low + span.high - o.a, 0.0)
        tops.append(replace(o, a=round(x, 3), b=round(
            span.low + into, 3), legs=(leg, 0.0)) if big else replace(
                o, a=round(span.high - into, 3), b=round(x, 3),
                legs=(0.0, leg)))


def _held_down(run: Run, want, bars, t) -> list:
    """More of the top bars that end at the last supports, where they do not
    go in far enough to take there all that they could."""
    for end in (0, 1):
        span = run.spans[-1 if end else 0]
        if (span.right if end else span.left) is None:
            continue
        # The first place out of the support.
        j = int(np.flatnonzero((run.x >= span.low - 1e-9) & (
            run.x <= span.high + 1e-9))[-1 if end else 0])
        edge = float(run.x[-1 if end else 0])

        def held(j=j) -> bool:
            rods = rods_of(run, bars, t)
            return bool(beams.worth(run, rods, False)[j] >= beams.needed(
                run, want, rods, False)[j] * .999)
        ours = sorted((b for b in bars if b.face == "high" and not b.base
                       and b.legs[end] and abs((b.b if end else b.a) - edge)
                       < .5), key=lambda b: b.layer)
        if not ours:
            base = next((b for b in bars if b.face == "high" and b.base
                         and b.legs[end]), None)
            if base is None or held():
                continue
            # One beside those that are there, as far as it is needed.
            far = max(.25 * (span.high - span.low), .60)
            a, b = (span.high - far, base.b) if end else (
                base.a, span.low + far)
            ours = [Bars("high", base.steel, base.d, 1, round(a, 3), round(
                b, 3), (0.0, base.legs[1]) if end else (base.legs[0], 0.0),
                0, spots(run, float(run.width[j]), t, base.d, 1, base.count),
                False)]
            bars.append(ours[0])
        width = float(run.width[j])
        thick = max(b.d for b in bars if b.face == "high" and b.layer == 0)
        for _k in range(12):
            if held():
                break
            for b in ours:
                room = per_layer(run, width, t, thick, True) - along(
                    bars, "high", float(run.x[j])) \
                    if b.layer == 0 else per_layer(run, width, t, b.d, True)
                if b.count < room:
                    b.count += 1
                    b.across = spots(run, width, t, b.d, b.count, 0
                                     if b.layer else along(
                                         bars, "high", float(run.x[j])))
                    break
            else:                         # no room left: a layer under them
                last = ours[-1]
                if last.layer >= 2 or per_layer(run, width, t, last.d,
                                                True) < 2:
                    break
                ours.append(replace(last, layer=last.layer + 1, count=2,
                                    across=spots(run, width, t, last.d, 2)))
                bars.append(ours[-1])
    return bars


def _at_tips(run: Run, want, bars, steel, t) -> list:
    """More top bars at the tip of a cantilever that carries something there,
    while those that get to it do not hold it."""
    for span in run.spans:
        if span.held:
            continue
        end = span.right is None
        width = float(run.width[run.at(span.middle)])
        for _k in range(12):
            rows: list = []
            beams._tips(run, rows, want, rods_of(run, bars, t), steel)
            if not any(c.result == beams.FAIL for _x, c in rows):
                break
            own = [b for b in bars if b.face == "high" and not b.layer
                   and b.a < span.middle < b.b and b.legs[end]]
            if not own:
                break
            base = min(own, key=lambda b: b.base)
            room = per_layer(run, width, t, max(b.d for b in own), True) - (
                0 if base.base else along(bars, "high", span.middle))
            if base.count >= room:
                break
            base.count += 1
            base.across = spots(run, width, t, base.d, base.count, 0
                                if base.base else along(
                                    bars, "high", span.middle))
    return bars


def _anchored(run: Run, want, bars, steel, d, t) -> list:
    """More bars of the bottom taken into the last supports, when the corner
    ones do not hold what the struts push out there (18.3.2.4.1)."""
    for end in (0, 1):
        span = run.spans[-1 if end else 0]
        hold = span.right if end else span.left
        if hold is None or hold.kind == "other" or not span.held or run.wall:
            continue
        # The first place out of the support, where a moment may pull them.
        j = int(np.flatnonzero((run.x >= span.low - 1e-9) & (
            run.x <= span.high + 1e-9))[-1 if end else 0])
        for _k in range(12):
            rows: list = []
            rods = rods_of(run, bars, t)
            beams._ends(run, rows, want, rods, span, steel)
            bad = [c for x, c in rows if c.result == beams.FAIL and abs(
                x - hold.x) < hold.high - hold.low + .01]
            if not bad and beams.worth(run, rods, True)[j] >= beams.needed(
                    run, want, rods, True)[j] * .999:
                break
            x, leg = _tip(run, end, d, False, steel)
            short = [b for b in bars if b.face == "low" and not b.base
                     and b.a < span.middle < b.b
                     and (b.b < x - .01 if end else b.a > x + .01)]
            if short:
                b = min(short, key=lambda b: b.layer)
                if end:
                    b.b, b.legs = x, (b.legs[0], leg)
                else:
                    b.a, b.legs = x, (leg, b.legs[1])
                continue
            # None left to take there: another one, by itself.
            width = float(run.width[run.at(span.middle)])
            per = per_layer(run, width, t, d, False)
            low = [b for b in bars if b.face == "low" and not b.base
                   and b.a < span.high and b.b > span.low]
            if low:
                there = along(bars, "low", span.middle)
                b = next((b for b in low if b.count < (
                    per if b.layer else per - there)), None)
                if b is not None:
                    b.count += 1
                    b.across = spots(run, width, t, b.d, b.count, 0
                                     if b.layer else there)
                    continue
                last = max(low, key=lambda b: b.layer)
                if last.layer < 2 and per >= 2:    # over them
                    bars.append(replace(last, layer=last.layer + 1, count=2,
                                        across=spots(run, width, t, last.d,
                                                     2)))
                    continue
            elif per >= 2 or per > along(bars, "low", span.middle):
                # Beside the corner ones, or over them.
                over = per <= along(bars, "low", span.middle)
                a, la = _tip(run, 0, d, False, steel) if not span.goes[0] \
                    else (span.left.x - .05, 0.0)
                b, lb = _tip(run, 1, d, False, steel) if not span.goes[1] \
                    else (span.right.x + .05, 0.0)
                bars.append(Bars("low", steel, d, 1 + over, round(
                    a, 3), round(b, 3), (la, lb), int(over), spots(
                        run, width, t, d, 1 + over, 0 if over else along(
                            bars, "low", span.middle)), False))
                continue
            break
    return bars


# ---- stirrups --------------------------------------------------------------------------------------

def _into(run: Run, hold, face: float, way: int) -> float:
    """Where the stirrups of a span end: at the face of what holds it, at its
    axis, or as near its far side as the cover lets."""
    how = run.rules.get(getattr(hold, "kind", ""), "face")
    if hold is None or how == "face" or hold.kind not in ("column", "beam"):
        return face
    far = hold.high if way > 0 else hold.low
    last = far >= float(run.x[-1]) - .05 if way > 0 else far <= float(
        run.x[0]) + .05
    # Over a support they go on past, those of the next span go on.
    return far - way * (run.cover + .01) if how == "out" and last else hold.x


def _legs(run: Run, want, t: float, span) -> int:
    here = (run.x >= span.low) & (run.x <= span.high)
    wide = float(run.width[here].max())
    d = float(np.minimum(want.d_low, want.d_high)[here].min())
    most = code.beam_legs(d, bool((want.ratio[here] > .20).any()))
    legs = 2
    while (wide - 2 * run.cover - t) / (legs - 1) > most \
            + 1e-6:
        legs += 2
    return legs


def _first_off(hold, s: float) -> float:
    """How far from a face the first stirrup stands: over a beam that holds
    the line they go on, no farther apart than beside it."""
    if hold is not None and hold.kind == "beam":
        return min(max((s - (hold.high - hold.low)) / 2, .01), .05)
    return min(.05, s / 2)


def _largest(run: Run, span) -> int:
    """Where the section of a span is the largest."""
    here = np.flatnonzero((run.x >= span.low) & (run.x <= span.high))
    return int(here[(run.width * run.height)[here].argmax()])


def _spaced(most: float) -> float | None:
    fits = [s for s in SPACINGS if s <= most + 1e-6]
    return max(fits) if fits else None


def _stretched(runs: list, least: float, calm: float) -> list:
    """Stretches of stirrups, those closer together no shorter than
    ``least``: they take it from what is beside them, which goes with them
    when it is left shorter than ``calm``."""
    runs = [list(r) for r in runs]
    for k, (hard, p, q) in enumerate(runs):
        more = least - (q - p)
        if not hard or more <= 1e-6:
            continue
        sides = [j for j in (k - 1, k + 1) if 0 <= j < len(runs)]
        for j in sides:
            give = more / len(sides)
            if j < k:
                runs[k][1] = runs[j][2] = max(p - give, runs[j][1])
            else:
                runs[k][2] = runs[j][1] = min(q + give, runs[j][2])
    out: list = []
    for hard, p, q in runs:
        hard = hard or q - p < calm and len(runs) > 1
        if q - p <= 1e-6:
            continue
        if out and out[-1][0] == hard:
            out[-1][2] = q
        else:
            out.append([hard, p, q])
    return out


def stirrups(run: Run, want, steel: str, t: float, thicker=()
             ) -> list | None:
    """The stirrups of a line of that bar; None when they come too near one
    another. ``thicker``: those that may stand, farther apart, where these
    would be too near."""
    out = []
    for span in run.spans:
        k = _largest(run, span)
        w, h = float(run.width[k]), float(run.height[k])
        legs = _legs(run, want, t, span)
        one = code.area(t)
        need = np.maximum(np.maximum(want.hoops, want.least_hoops) / legs,
                          want.leg)
        need = np.where(want.leg > 0, np.maximum(
            need, want.least_hoops / legs), need)
        for g in run.hung:
            if span.a - 1e-6 <= g.x <= span.b + 1e-6:
                a = max(g.x - h / 2, span.low)
                b = min(g.x + h / 2, span.high)
                zone = (run.x >= a - 1e-9) & (run.x <= b + 1e-9)
                need = need + zone * g.force * g.part / cs.stirrup_stress(
                    steel) / legs / max(b - a, .10)
        d = float(np.minimum(want.d_low, want.d_high)[
            (run.x >= span.low) & (run.x <= span.high)].min())
        x = run.x
        inside = (x >= span.low) & (x <= span.high)
        cap = np.array([code.beam_stirrups(d, r > .67) for r in want.ratio])
        allowed = np.minimum(one / np.maximum(need, 1e-9), cap)
        if run.rules["even"]:             # the same from both ends
            allowed = np.minimum(allowed, np.interp(
                span.low + span.high - x, x, allowed))
        # One distance for what the middle asks for, and closer stretches
        # where it is not enough.
        loose = _spaced(float(cap[inside].max()))
        zones, a = [], span.low
        idx = np.flatnonzero(inside)
        if loose is None or not len(idx):
            return None
        middle = _spaced(float(np.median(allowed[idx])))
        if middle is None:
            return None
        tight = allowed[idx] < middle - 1e-6
        runs, start = [], 0
        for j in range(1, len(idx) + 1):
            if j == len(idx) or tight[j] != tight[start]:
                runs.append([bool(tight[start]), float(x[idx[start]]), float(
                    x[idx[j - 1]])])
                start = j
        # Short stretches go with what is by them.
        long = span.high - span.low
        brief = run.rules["run"]
        calm = max(brief, run.rules["run_middle"] * long)
        merged: list = []
        for hard, p, q in runs:
            if merged and (merged[-1][0] == hard or (
                    not hard and q - p < calm)):
                merged[-1][2] = q
            elif merged and not merged[-1][0] and merged[-1][2] - merged[
                    -1][1] < calm:
                merged[-1] = [True, merged[-1][1], q]
            else:
                merged.append([hard, p, q])
        merged = _stretched(merged, run.rules["run_part"] * long, calm)
        round_ = 2 * (w - 2 * run.cover - t) + 2 * (
            h - 2 * run.cover - t)
        hooks = 2 * code.stirrup_tail(t, run.hook) + 2 * t
        if legs > 2:
            inner = (w - 2 * run.cover - t) / (legs - 1)
            round_ += (legs // 2 - 1) * (2 * inner + 2 * (
                h - 2 * run.cover - t))
            hooks *= legs // 2
        for hard, p, q in merged:
            here = (x >= p - 1e-9) & (x <= q + 1e-9) & inside
            s = _spaced(float(allowed[here].min()))
            # A thicker one where it would stand at ten or less.
            size = (steel, t)
            for steel2, t2 in thicker if (s or 0) < .10 - 1e-6 else ():
                k2 = code.area(t2) / one * cs.stirrup_stress(
                    steel2) / cs.stirrup_stress(steel)
                s2 = _spaced(float(np.minimum(allowed[here] * k2, cap[here]
                                              ).min()))
                if s2 is not None and s2 >= .10 - 1e-6:
                    s, size = s2, (steel2, t2)
                    break
            if s is None:
                return None
            zones.append([p, q, s, size])
        # The first stands 5 cm from the face, and each stretch begins one
        # distance after the last.
        a = span.low + _first_off(span.left, zones[0][2])
        end = span.high - _first_off(span.right, zones[-1][2])
        ins = [_into(run, hold, face, way) for hold, face, way in (
            (span.left, span.low, -1), (span.right, span.high, 1))]
        a -= zones[0][2] * max(math.floor(
            (a - ins[0]) / zones[0][2] - 1e-6), 0) if ins[
                0] < span.low - 1e-6 else 0
        end += zones[-1][2] * max(math.floor(
            (ins[1] - end) / zones[-1][2] - 1e-6), 0) if ins[
                1] > span.high + 1e-6 else 0
        if run.rules["even"] and len(zones) > 1:
            out += _mirrored(span, zones, a, legs, round_ + hooks)
            continue
        first = len(out)
        for j, (p, q, s, (steel_, t_)) in enumerate(zones):
            stop = end if j == len(zones) - 1 else q
            if stop - a < 0 and j == len(zones) - 1 and out \
                    and first < len(out):
                # What is left by the support is less than a distance: the
                # stretch before gives one of its own for it.
                last = out.pop()
                back = last.b - last.spacing if last.b > last.a + 1e-6 \
                    else last.a
                if s >= .75 * last.spacing or back <= last.a + 1e-6:
                    a = last.a
                    s = min(s, last.spacing)
                else:
                    out.append(replace(last, b=round(back, 4)))
                    a = back + min(s, last.spacing)
            if stop - a < 0:
                continue
            many = max(math.ceil((stop - a) / s - 1e-6), 0)
            if j < len(zones) - 1:
                if zones[j + 1][2] < s:   # it stops before a closer one
                    many = max(int((stop - a) / s + 1e-6), 0)
                b = a + many * s
                out.append(Loops(steel_, t_, legs, s, round(a, 4), round(
                    b, 4), round_ + hooks))
                a = b + min(s, zones[j + 1][2])
            else:
                many = max(many, 1)
                s2 = (stop - a) / many
                out.append(Loops(steel_, t_, legs, math.floor(max(
                    s2, .02) * 1e5) / 1e5, round(a, 4), round(stop, 4),
                    round_ + hooks))
    return out


def _mirrored(span, zones, a: float, legs: int, long: float) -> list:
    """The stirrups of a span the same from its two ends: the closer
    stretches of the one that has more of them, and what is left of the
    middle between."""
    whole, middle = span.low + span.high, span.middle
    k = next((k for k, z in enumerate(zones) if z[0] <= middle <= z[1]),
             len(zones) // 2)
    left, right = zones[:k], [[whole - q, whole - p, *rest] for p, q, *rest
                              in reversed(zones[k + 1:])]
    if len(left) < len(right):
        left, right = right, left
    left = [list(z) for z in left]
    for one, other in zip(left, right):
        one[1] = max(one[1], other[1])
        one[2], one[3] = min((one[2], one[3]), (other[2], other[3]),
                             key=lambda o: o[0])
    _p, _q, wide, (steel, t) = zones[k]
    out, b = [], a
    for j, (_p, q, s, (steel_, t_)) in enumerate(left):
        then = left[j + 1][2] if j + 1 < len(left) else wide
        n = math.ceil((min(q, middle) - a) / s - 1e-6) if then >= s else int(
            (min(q, middle) - a) / s + 1e-6)
        b = a + max(n, 0) * s
        if b + min(s, then) > middle:
            break
        out.append(Loops(steel_, t_, legs, s, round(a, 4), round(b, 4),
                         long))
        a = b + min(s, then)
    stop = whole - a
    s = wide
    if out and stop - a < 1e-6 or not out and len(left):
        # No middle is left: the closest all along.
        a = out[0].a if out else a
        s, (steel, t) = min(((z[2], z[3]) for z in zones), key=lambda o: o[0])
        out, stop = [], whole - a
    n = max(math.ceil((stop - a) / s - 1e-6), 1)
    between = Loops(steel, t, legs, math.floor((stop - a) / n * 1e5) / 1e5,
                    round(a, 4), round(stop, 4), long)
    return [*out, between, *[replace(o, a=round(whole - o.b, 4), b=round(
        whole - o.a, 4)) for o in reversed(out)]]


def as_span(run: Run, bars, span, face: str) -> list:
    """The bars besides those from end to end of a ``face`` with every other
    span, or the top of every other support, as they are in ``span``: as far
    from the faces of each, and held at the ends of the beam as the code
    asks there."""
    rows = [o for o in bars if o.face == face and not o.base]
    rest = [o for o in bars if o not in rows]
    last = len(run.spans) - 1
    if face == "low":
        mine = [o for o in rows if span.a <= (o.a + o.b) / 2 <= span.b]
        out = list(mine)
        for s in run.spans:
            if s is span:
                continue
            k = (s.high - s.low) / (span.high - span.low)
            for o in mine:
                ends, legs = [], []
                for end, (at, face_, here, hold, goes) in enumerate((
                        (o.a, span.low, s.low, s.left, s.goes[0]),
                        (o.b, span.high, s.high, s.right, s.goes[1]))):
                    way = 1 if end else -1
                    x, leg = here + (at - face_) * k, 0.0
                    if (at - face_) * way >= -1e-3:    # into what holds it
                        x, leg = (hold.x + way * .05, 0.0) if goes else _tip(
                            run, end, o.d, False, o.steel)
                    ends.append(round(x, 3))
                    legs.append(leg)
                out.append(replace(o, a=ends[0], b=ends[1],
                                   legs=tuple(legs)))
        return rest + out
    holds = [run.spans[0].left, *(s.right for s in run.spans)]
    faces = [(h.low, h.high) if h is not None else (e, e) for h, e in zip(
        holds, [run.spans[0].low, *(s.high for s in run.spans)])]

    def of(o) -> int:
        return min(range(len(holds)), key=lambda j: abs(
            sum(faces[j]) / 2 - (o.a + o.b) / 2))
    i = run.spans.index(span)
    at = {j: [o for o in rows if of(o) == j] for j in range(len(holds))}
    out = at[i] + at[i + 1]
    for j in range(len(holds)):
        if j in (i, i + 1) or holds[j] is None:
            continue
        ends = (0, last + 1)
        near = (i, i + 1) if j < i else (i + 1, i)
        # An end as an end, what is between spans as what is.
        k = next((n for n in near if at[n] and (n in ends) == (j in ends)),
                 next((n for n in near if at[n]), None))
        for o in at[k] if k is not None else ():
            before, after = faces[k][0] - o.a, o.b - faces[k][1]
            if k in ends:                 # as far to both sides, or turned
                before = after = after if k == 0 else before
            a, b, legs = faces[j][0] - before, faces[j][1] + after, [0.0, 0.0]
            if j == 0:
                a, legs[0] = _tip(run, 0, o.d, True, o.steel)
            if j == last + 1:
                b, legs[1] = _tip(run, 1, o.d, True, o.steel)
            out.append(replace(o, a=round(a, 3), b=round(b, 3),
                               legs=tuple(legs)))
    return rest + out


def cut(b: Bars, at: float, lap: float, how: str) -> tuple | None:
    """A set in two that lap by ``lap`` near ``at``: with its ``middle``
    there, or ``before`` it or ``after`` it; moved along to where the whole lap
    fits, None when the bar is too short for it."""
    low = at - {"middle": lap / 2, "before": lap, "after": 0.0}[how]
    if b.b - b.a < lap + .40 - 1e-6:
        return None
    low = min(max(low, b.a + .20), b.b - .20 - lap)
    return replace(b, b=round(low + lap, 3), legs=(b.legs[0], 0.0)), replace(
        b, a=round(low, 3), legs=(0.0, b.legs[1]))


def tied(run: Run, d: Design, t: float) -> list:
    """The ties at each stirrup that hold the bars of the first layer of each
    face no leg does: ``(x, v, from, to)``."""
    out = []
    for q in d.loops:
        over = (q.b - q.a) - (q.count - 1) * q.spacing
        for j in range(q.count):
            x = q.a + over / 2 + j * q.spacing
            k = run.at(x)
            w, h = float(run.width[k]), float(run.height[k])
            half = w / 2 - run.cover - q.d / 2
            legs = [-half + 2 * half * i / (q.legs - 1)
                    for i in range(q.legs)]
            z0 = run.cover + d.t / 2
            for v in [v for face in ("low", "high") for v in sorted({
                    round(r.v, 3) for r in rods_of(run, [
                        b for b in d.bars if b.face == face and not b.layer
                        and b.a <= x <= b.b], d.t)})]:
                if min(abs(v - leg) for leg in legs) > .035:
                    legs.append(v)
                    out.append((round(x, 3), v, round(z0, 4), round(
                        h - z0, 4)))
    return out


def _side_bars(run: Run, want, criteria, t: float) -> list | None:
    """The bars of the sides, with what is short near a support, where they
    are not all held, made up: those that come the nearest."""
    here = np.zeros(len(run.x), bool)
    for span in run.spans:
        here |= (run.x >= span.low) & (run.x <= span.high)
    here &= want.sides > 1e-9
    best, least, more = None, np.inf, 1.0
    for _k in range(4):
        out = _sides_for(run, want, criteria, t, more)
        if out is None or run.wall or not here.any():
            return best or out
        have = beams.worth(run, rods_of(run, out, t), True, side=True) / 2
        lack = float((want.sides[here] / np.maximum(have[here], 1e-9)).max())
        if lack < least:
            best, least = out, lack
        if lack <= 1.001 or lack > 4:
            break
        more *= lack * 1.01
    return best or out


def _sides_for(run: Run, want, criteria, t: float, more: float
               ) -> list | None:
    """The bars of the sides: the skin of a deep beam (17.3.5.2.3) and those
    of the torsion."""
    out = []
    for span in run.spans:
        j = _largest(run, span)
        w, h = float(run.width[j]), float(run.height[j])
        here = (run.x >= span.low) & (run.x <= span.high)
        twist = float(want.sides[here].max())
        skin = run.rules["skin"]
        deep = h > (skin["from"] or code.BEAM_SKIN) + 1e-6
        if not deep and twist <= 1e-9:
            continue
        d = float(want.d_low[j])
        apart = min(d / 3, skin["apart"] or code.SKIN_APART) if deep else .35
        need = max(twist * more, code.least_skin(w, h) if deep else 0.0,
                   skin["least"] * w * h if deep else 0.0)
        inside = h - 2 * (run.cover + t + .0075)
        many = max(int(math.ceil(inside / apart - 1e-6)) - 1, 1)
        for steel, s in criteria.bars("beam_skin") + [
                bar for bar in criteria.bars("beam_main")]:
            count = max(many, int(math.ceil(need / code.area(s) - 1e-3)))
            if inside / (count + 1) >= .07:
                break
        else:
            return None
        lb = code.basic_anchorage(run.concrete, steel, s, False)
        ends, legs = [], []
        for end, (hold, goes) in enumerate(zip((span.left, span.right),
                                               span.goes)):
            way = 1 if end else -1
            face = span.high if end else span.low
            if goes:
                far = max(.05, lb - abs(hold.x - face)) if twist > 1e-9 \
                    else .05
                ends.append(hold.x + way * far)
                legs.append(0.0)
            else:                         # bent across the beam at its end
                ends.append(_tip(run, end, s, False, steel)[0])
                legs.append(_up(min(max(code.hook_leg(steel, s), .07),
                                    w - 2 * (run.cover + t)), .01)
                            if twist > 1e-9 else 0.0)
        out.append(Bars("sides", steel, s, count, round(ends[0], 3), round(
            ends[1], 3), tuple(legs)))
    return out

# ---- the whole line -----------------------------------------------------------------------------------

def _compose(run: Run, criteria, hoop, low, high, hanger) -> Design | None:
    """The line with those bars: ``low`` and ``high`` are ``(steel, base,
    reinforcing)``; None when they do not fit."""
    steel, d1, e1 = low
    _s, _d, e2 = high
    hang_steel, d2 = hanger
    t = hoop[1]
    if min(d1, d2) < t - 1e-6:
        return None
    stock = criteria["stock"]
    rods: list = []
    bars = None
    for _turn in range(3):
        want = beams.asked(run, rods, hoop, steel)

        def pushed(hold) -> bool:
            # From face to face, where the bars of both spans end.
            on = (run.x >= hold.low - .05) & (run.x <= hold.high + .05)
            on[run.at(hold.x)] = True
            # Or what is pulled beside it, by the moments gone along
            # (17.4.2.2).
            return bool(run.m[:, on].max() > 1e-3 * run.concrete.fctm
                        * run.width[0] * run.height[0] ** 2
                        or want.low_far[on].max() > beams.NOTHING)
        rules = run.rules
        apart = rules["hangers"] == "lapped" and not _stepped(run) \
            and not run.wall
        base_low = _bottoms(run, steel, d1, pushed, stock, want, t)
        many = 2
        if rules["part_top"]:
            many = _share(run, want.high_far, ~beams.at_ends(run), rules[
                "part_top"], d2, per_layer(run, float(run.width.min()), t,
                                           d2, True))
        base_high = [] if apart else _hangers(run, hang_steel, d2, stock,
                                              many)
        more_low = _reinforced(run, want, base_low, hoop, steel, e1, d1,
                               False, stock)
        more_high = _reinforced(run, want, base_high, hoop, steel, e2, d2,
                                True, stock)
        if more_low is None or more_high is None:
            return None
        if apart:
            base_high = _between(run, more_high, hang_steel, d2, stock)
        # A thinner bar over a thicker one comes too near it.
        if any(b.layer for b in more_low) and e1 < d1 - 1e-6 or any(
                b.layer for b in more_high) and e2 < d2 - 1e-6:
            return None
        bars = [*base_low, *more_low, *base_high, *more_high]
        _whole(run, bars, stock)
        now = rods_of(run, bars, t)
        same = [(r.z, r.a, r.b) for r in now] == [
            (r.z, r.a, r.b) for r in rods]
        rods = now
        if same:
            break
    if run.wall:
        j = run.at(run.spans[0].middle)
        most = float(beams._least(run, steel, True, run.height - .05)[j])
        for b in bars:
            b.count = max(b.count, math.ceil(most / code.area(b.d) - 1e-3))
            if b.count > per_layer(run, float(run.width[j]), t, b.d,
                                   b.face == "high"):
                return None
    bars = _held_down(run, want, _anchored(run, want, bars, steel, e1, t), t)
    bars = _at_tips(run, want, bars, steel, t)
    bars = _joined(bars)
    sides = _side_bars(run, want, criteria, t)
    if sides is None:
        return None
    want = beams.asked(run, rods_of(run, bars, t), hoop, steel)
    loops = stirrups(run, want, *hoop, [
        b for b in criteria.bars("beam_stirrup") if t + 1e-6 < b[1]
        <= float(run.width.min()) / 10 + 1e-6] if run.rules["sizes"] else ())
    if loops is None:
        return None
    out = Design([*bars, *sides], loops)
    if run.rules["tied"]:
        out.tie = t
        out.ties = tied(run, out, t)
    return out


def _joined(bars) -> list:
    """The bars that go beside the base ones from end to end, as they do, are
    of their set."""
    out = list(bars)
    for more in bars:
        if more.base or more.layer:
            continue
        base = next((b for b in out if b.base and b.face == more.face
                     and (b.steel, b.d, b.legs) == (more.steel, more.d,
                                                    more.legs)
                     and abs(b.a - more.a) < .02 and abs(b.b - more.b)
                     < .02), None)
        if base is not None:
            base.count += more.count
            out.remove(more)
    return out


#: The checks of :func:`core.calc_beams.verify` more steel does not put
#: right: the section has to change.
SECTION = ("Pressed struts, shear and torsion", "Sag in time (l/250)",
           "Sag of the load of use (l/350)",
           "Sag after the walls are up (l/500 and 10 mm)",
           "How fast the floor swings",
           "Width of a beam that nothing holds sideways")


def options(run: Run, criteria) -> list[Design]:
    """The ways to arm the line with the bars of the work, not yet held
    against the forces, the cheapest first."""
    run = run.fewer()
    mains = criteria.bars("beam_main")
    hangers = criteria.bars("beam_hanger")
    chosen = criteria["standard"].get("beam") or {}
    if chosen.get("first"):
        first = tuple(chosen["first"])
        mains = sorted(mains, key=lambda b: abs(b[1] - first[1]))[
            :max(int(chosen.get("sizes", 2)), 1)]
        mains.sort(key=lambda b: b[1])
    hoops = [(s, t) for s, t in criteria.bars("beam_stirrup")
             if .005 - 1e-6 <= t <= run.width.min() / 10 + 1e-6]
    made: list[Design] = []

    def goes(table: str, base: float, more: float) -> bool:
        """Whether the criteria let bars of ``more`` reinforce those."""
        fits = run.rules[table].get(f"{base * 1000:g}")
        return not fits or more == base or any(
            abs(more - f) < 1e-6 for f in fits)
    for hoop in hoops:
        found = []
        for n, (steel, d) in enumerate(mains):
            for more in mains[n:]:
                if more[0] != steel or not goes("with_low", d, more[1]):
                    continue
                hangs = [h for h in hangers if h[1] >= hoop[1] - 1e-6][:2]
                if more == (steel, d) and more not in hangs:
                    hangs.append(more)     # one size all over
                for hang in hangs:
                    if not goes("with_top", hang[1], max(more[1], hang[1])):
                        continue
                    got = _compose(run, criteria, hoop, (
                        steel, d, more[1]), (steel, d, max(
                            more[1], hang[1])), hang)
                    if got is not None:
                        found.append(got)
        made += found
        if found and min(k.spacing for k in found[0].loops) >= .10 - 1e-6:
            break                          # thicker ones serve no better
    if run.ledge is not None:
        from core import ledge
        bars = ledge.design(run.ledge, run, criteria)
        long = sum(k.ends[1] - k.ends[0] for k in run.stretches)
        for g in made:
            g.ledge, g.ledge_kg = bars, ledge.kilos(run.ledge, bars,
                                                    run.cover, long)
    return sorted(made, key=lambda g: g.cost())


def short(d: Design) -> int:
    """How many of the checks fail that more steel would put right."""
    return sum(c.name not in SECTION for c in d.verdict.fails)


def _first(run: Run, found: list, key) -> Design | None:
    """The first of ``found`` by ``key`` that passes; when none does, the one
    that fails the least of the first few."""
    tried = []
    for g in sorted(found, key=key)[:12]:
        if g.verdict is None:
            judge(run, g)
        if not short(g):
            return g
        tried.append(g)
    return min(tried, key=short) if tried else None


def three(run: Run, criteria, prices: dict | None = None) -> dict:
    """The three proposals of a line: ``least`` steel, the most ``plain`` —
    one size, the fewest different bars — and the one ``best``, the cheapest
    of steel and work; none when nothing fits in it."""
    found = options(run, criteria)
    if not found:
        return {}
    return {name: _first(run, found, key) for name, key in _keys(
        prices).items()}


def _keys(prices) -> dict:
    return {"least": lambda g: (round(g.kg, 2), g.marks),
            "plain": lambda g: (len(g.sizes), g.marks, round(g.kg, 2)),
            "best": lambda g: (round(g.cost(prices), 2), g.marks)}


def design(run: Run, criteria, prices: dict | None = None) -> Design | None:
    """The bars the line is given: the ones the user asked for of the three,
    the best by default."""
    which = (criteria["standard"].get("beam") or {}).get("choose", "best")
    return _first(run, options(run, criteria), _keys(prices)[which])


def refused(run: Run) -> str:
    """Why no bars serve the line, said to the user."""
    return tr("{name}: the bars it needs do not fit in its section with the "
              "bars of the work; make it deeper or wider", name=run.name)


# ---- in the model ----------------------------------------------------------------------------------------

def read_back(run: Run, sets: dict) -> Design:
    """The bars the model has in a line, as sets that can be changed and
    placed again."""
    from core.rebar_check import _lines, layout_of, stirrup_legs
    bars, loops, ties, tie = [], [], [], .005
    every = [(k, s) for k in run.stretches for s in sets.get(k.member.id, ())]
    hoops = [s for _k, s in every if layout_of(s) == "Stirrups"
             or layout_of(s) == "Drawn" and s.set.get("partition") == "hoop"]
    webs = [(k, s) for k, s in every if layout_of(s) == "Girders"]
    lattice = _lattice_of(webs)
    t = hoops[0].diameter if hoops else 0.0 if lattice else .005
    for k in run.stretches:
        m = k.member
        for s in sets.get(m.id, ()):
            what = layout_of(s)
            if what in ("Longitudinal", "Sides"):
                alike: dict = {}
                for r in _lines(m, [s]):
                    a, b = sorted((k.x(r.start), k.x(r.end)))
                    alike.setdefault((round(a, 3), round(b, 3), round(r.z, 3)
                                      if what != "Sides" else 0.0),
                                     []).append(r)
                for (a, b, z), rows in alike.items():
                    r = rows[0]
                    if lattice and r.steel == "CA-60" and r.diameter in (
                            lattice.sizes[1], lattice.sizes[3]):
                        continue          # a chord of the girders
                    legs = r.legs if k.way > 0 else r.legs[::-1]
                    low = z < m.height / 2
                    deep = z if low else m.height - z
                    layer = 0 if what == "Sides" else max(round(
                        (deep - height_of(run, t, r.diameter, 0))
                        / (r.diameter + max(r.diameter, .02))), 0)
                    across = () if what == "Sides" else tuple(sorted(
                        round(q.v * k.way, 4) for q in rows))
                    span = [p for p in run.spans if a <= p.middle <= b]
                    bars.append(Bars(
                        "sides" if what == "Sides" else "low" if low
                        else "high", r.steel, r.diameter, len(rows) // (
                            2 if what == "Sides" else 1), a, b, tuple(
                                round(v, 3) for v in legs), layer, across,
                        bool(span) and layer == 0 and len(rows) >= 2))
            elif what == "Stirrups" or s in hoops:
                legs, _apart = stirrup_legs(m, s)
                at = sorted(k.x(u) for u in legs)
                if at:
                    gap = (at[-1] - at[0]) / max(len(at) - 1, 1) or .20
                    loops.append(Loops(
                        s.grade, s.diameter, max(legs.values()), round(
                            gap, 5), round(at[0], 4), round(at[-1], 4) + (
                                1e-3 if len(at) == 1 else 0.0),
                        s.bars[0].length))
            elif what == "Drawn":
                use = s.set.get("partition")
                lines = [m.local(b.points) for b in s.bars]
                if use == "sides":
                    r = beams.side_rod(k, s, lines[0])
                    bars.append(Bars("sides", s.grade, s.diameter,
                                     len(lines) // 2, round(r.a, 3), round(
                                         r.b, 3), r.legs, 0, (), False))
                elif use == "clip":
                    alike = {}
                    for p in lines:
                        a, b = sorted(k.x(float(u)) for u in (
                            p[:, 0].min(), p[:, 0].max()))
                        alike.setdefault((round(a, 3), round(b, 3)),
                                         []).append(p)
                    for (a, b), rows in alike.items():
                        bars.append(Bars(
                            "clip", s.grade, s.diameter, len(rows), a, b, (
                                round(float(abs(np.diff(rows[0][1:3, 1])[
                                    0])), 3), 0.0), base=False))
                elif use == "tie":
                    tie = s.diameter
                    ties += [(round(k.x(float(p[:, 0].mean())), 3), round(
                        float(p[:, 1].mean()) * k.way, 3), round(float(
                            p[:, 2].min()), 4), round(float(p[:, 2].max()),
                                                      4)) for p in lines]
    out = Design(sorted(bars, key=lambda b: (b.face, b.layer, b.a)),
                 _grouped(loops), lattice, ties=ties, tie=tie)
    if run.ledge is not None:
        from core import ledge
        out.ledge = ledge.read_back([s for _k, s in every])
        if out.ledge is not None:
            out.ledge_kg = ledge.kilos(run.ledge, out.ledge, run.cover, sum(
                k.ends[1] - k.ends[0] for k in run.stretches))
    return out


def _grouped(loops) -> list[Loops]:
    """The stirrups by stretches, those side by side in one."""
    out: list = []
    for q in sorted(loops, key=lambda q: q.a):
        o = next((o for o in out if (o.d, o.steel, o.legs) == (
            q.d, q.steel, q.legs) and abs(o.spacing - q.spacing) < 1e-3
            and 1e-4 < q.a - o.a < beams.BESIDE * o.group), None)
        if o is None:
            out.append(q)
        else:
            o.group += 1
    return out


def _lattice_of(webs) -> Lattice | None:
    """The girders whose diagonals the model has."""
    if not webs:
        return None
    k, s = webs[0]
    own = s.set["layout"]["Girders"]
    name = next((n for n, (h, _t, web, _l) in GIRDERS.items()
                 if abs(h - own["height"]) < 1e-3
                 and abs(web - s.diameter) < 1e-4), None)
    if name is None:
        return None
    ends = [x for k, s in webs for x in (
        k.x(u * k.member.long / k.member.length) for u in s.set[
            "placement"]["span"])]
    return Lattice(name, max(own["count"], 1), round(min(ends), 3), round(
        max(ends), 3))


def words(d: Design) -> str:
    """The bars of a line in a few words: those of its most armed span, and
    its stirrups."""
    size = {f: {} for f in ("low", "high")}
    for b in d.bars:
        if b.face in size:
            size[b.face][b.d] = max(size[b.face].get(b.d, 0), sum(
                o.count for o in d.bars if o.face == b.face and o.d == b.d
                and o.a <= (b.a + b.b) / 2 <= o.b))
    parts = []
    for face, name in (("low", tr("bottom")), ("high", tr("top"))):
        if size[face]:
            parts.append(name + " " + " + ".join(
                f"{n} ø {localized(f'{s * 1000:g}')}"
                for s, n in sorted(size[face].items(), reverse=True)))
    if d.loops:
        near = min(q.spacing for q in d.loops)
        parts.append(f"ø {localized(f'{d.loops[0].d * 1000:g}')} "
                     f"{tr('every')} {near * 100:.0f} cm")
    return " · ".join(parts)


def _lattice_sets(run: Run, lattice: Lattice, types: dict) -> list:
    """The girders piece by piece: their diagonals and their chords."""
    high, top, web, low = lattice.sizes
    out = []
    for k in run.stretches:
        m = k.member
        a, b = max(lattice.a, k.ends[0]), min(lattice.b, k.ends[1])
        if b - a < PITCH:
            continue
        ends = sorted(m.plan_of(k.u(x), m.height / 2) for x in (a, b))
        across = [v * k.way for v in lattice_across(run, lattice)]
        span = {"host": m.id, "from": round(ends[0], 4),
                "to": round(ends[1], 4)}
        chords = sorted(v + s * CHORDS / 2 for v in across for s in (-1, 1))
        out += [
            {**span, "layout": "girders", "type": types["CA-60", web],
             "spacing": PITCH, "height": high, "width": CHORDS,
             "across": across, "cover": run.cover},
            {**span, "layout": "bottom", "type": types["CA-60", low],
             "count": len(chords), "across": chords, "cover": run.cover},
            {**span, "layout": "top", "type": types["CA-60", top],
             "count": len(across), "across": across, "cover": round(
                 m.height - run.cover - low / 2 - high - top / 2, 4)}]
    return out


def placed(run: Run, d: Design, types: dict, partition: str = "") -> list:
    """The sets the engine is given (``rebar_place``): each in the piece its
    middle is in. ``types`` are the engine's types by steel and
    diameter."""
    out = []

    def drawn(k, steel, d_, use, lines) -> dict:
        """Bars drawn point by point, ``lines`` of ``x, v, z``."""
        return {"host": k.member.id, "layout": "drawn", "type": types[
            steel, d_], "cover": run.cover, "spacing": 0.0, "partition": use,
            "bars": [k.member.model([(k.u(x), v * k.way, z) for x, v, z in p]
                                    ).round(4).tolist() for p in lines]}
    for s in d.bars:
        if s.face != "clip":
            continue
        k = run.stretch((s.a + s.b) / 2)
        legs = clip_legs(run, k.member.width, d.t, s.d)
        near, far = (s.b, s.a) if clip_end(run, s) else (s.a, s.b)
        out.append(drawn(k, s.steel, s.d, "clip", [[
            (far, legs[0], z), (near, legs[0], z), (near, legs[1], z), (
                far, legs[1], z)] for z in (clip_height(
                    run, d.bars, s, d.t, j) for j in range(s.count))]))
    for k in run.stretches if d.ties else ():
        r = .010 + d.tie
        tail = code.stirrup_tail(d.tie, 135)
        mine = [[(x, v - r, z0 + tail), (x, v - r, z0), (x, v + r, z0), (
            x, v + r, z1), (x, v - r, z1), (x, v - r, z1 - tail)]
            for x, v, z0, z1 in d.ties if k.ends[0] <= x < k.ends[1] + 1e-6]
        if mine:
            out.append(drawn(k, d.loops[0].steel, d.tie, "tie", mine))
    for s in d.bars:
        if s.face == "clip":
            continue
        k = run.stretch((s.a + s.b) / 2)
        if run.ledge is not None and s.face == "sides":
            # The engine has them on the faces of the whole, not of the web.
            v = k.member.width / 2 - run.cover - d.t - s.d / 2
            low, high = (k.member.ledge.deep if k.member.ledge else 0.0,
                         k.member.height)
            a, b = ([(x, v - leg)] if leg else [] for x, leg in zip(
                (s.a, s.b), s.legs))      # bent across it
            out.append(drawn(k, s.steel, s.d, "sides", [
                [(x, side * q, z) for x, q in (*a, (s.a, v), (s.b, v), *b)]
                for side in (1, -1) for z in np.linspace(
                    low, high, s.count + 2)[1:-1]]))
            continue
        z = height_of(run, d.t, s.d, s.layer)
        if s.face != "low":
            z = k.member.height - z
        ends = [k.member.plan_of(k.u(x), z) for x in (s.a, s.b)]
        legs, across = list(s.legs), list(s.across)
        if run.ledge is not None and not across:
            across = list(spots(run, k.member.width, d.t, s.d, s.count))
        if k.way < 0:
            ends, legs = ends[::-1], legs[::-1]
            across = [-v for v in across]
        # From the line the whole goes along.
        across = [v + k.member.aside for v in across]
        row = {"host": k.member.id, "layout": {
            "low": "bottom", "high": "top", "sides": "sides"}[s.face],
            "type": types[s.steel, s.d], "count": s.count,
            "cover": run.cover, "from": round(ends[0], 4),
            "to": round(ends[1], 4)}
        if any(legs):
            row["legs"] = [round(v, 4) for v in legs]
        if s.layer:
            row["layer"] = s.layer
        if across and s.face != "sides":
            row["across"] = [round(v, 4) for v in across]
        out.append(row)
    if d.lattice:
        out += _lattice_sets(run, d.lattice, types)
    for s in (replace(s, a=s.a + j * s.d, b=s.b + j * s.d)
              for s in d.loops for j in range(s.group)):
        # Those that go over two pieces are cut at their joint.
        for k in run.stretches:
            a, b = max(s.a, k.ends[0] - 1e-6), min(s.b, k.ends[1] + 1e-6)
            if b - a < 1e-3:
                continue
            if run.ledge is not None:     # round the web alone
                out.append(drawn(k, s.steel, s.d, "hoop", _web_rings(
                    run, k.member, s, a, b)))
                continue
            ends = sorted(k.member.plan_of(k.u(x), k.member.height / 2)
                          for x in (a, b))
            out.append({
                "host": k.member.id, "layout": "stirrups",
                "type": types[s.steel, s.d], "cover": run.cover,
                "spacing": s.spacing, "from": round(ends[0], 4),
                "to": round(ends[1], 4), "stirrup_legs": s.legs,
                "hook": run.hook, "tail": round(max(code.stirrup_tail(
                    s.d, run.hook) / s.d, 5.0), 3)})
    if run.ledge is not None and d.ledge is not None:
        from core import ledge
        for k in run.stretches:
            for use, lines in ledge.lines(run.ledge, d.ledge, run.cover,
                                          *k.ends).items():
                steel, size = d.ledge.corner if use == "ledge_corner" else (
                    d.ledge.steel, d.ledge.stitch if use == "ledge_stitch"
                    else d.ledge.d)
                out.append(drawn(k, steel, size, use, lines))
    if partition:
        for row in out:
            row["partition"] = partition
    return out


def _web_rings(run: Run, m, s: Loops, a: float, b: float) -> list:
    """The stirrups of a web drawn one by one, with their hooks: side by side
    when they have more than two legs."""
    from core.column_ties import Shape
    off = run.cover + s.d / 2
    z0, z1 = off, m.height - off
    many = max(s.legs // 2, 1)
    sides = np.linspace(-m.width / 2 + off, m.width / 2 - off, 2 * many)
    rings = [Shape(((q, z1), (p, z1), (p, z0), (q, z0)), True).drawn(s.d)
             for p, q in zip(sides[::2], sides[1::2])]
    n = max(int(round((b - a) / s.spacing)), 0)
    return [[(a + k * s.spacing, v, z) for v, z in ring]
            for k in range(n + 1) for ring in rings]
