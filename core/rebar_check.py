# SPDX-License-Identifier: GPL-3.0-or-later
"""The bars drawn in the model against the detailing rules of NBR 6118: what
Calculation › Check Reinforcement shows.

The bars are read where they lie (:mod:`core.bim_bars`), not as they were
asked for. Without the forces, what hangs on them ends as ``force``: over the
most any force allows it is wrong, within what every force allows it is
right, and between the two it waits for the design. Nothing is told as right
that was not looked at."""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from core import bim_members, column_ties
from core import nbr6118 as code
from core.bim_bars import BarSet, bar_sets
from core.bim_members import Beam, Column, Member, Members, Slab
from core.calc_checks import (FAIL, FORCE, PASS, SAME, UNVERIFIED, Check,
                              Report, compared)
from core.calc_criteria import Criteria
from core.i18n import tr
from core.units import localized

#: Bars this near one another, across the piece, are on one line.
_LINE = 0.004


def layout_of(bars: BarSet) -> str:
    """The name of the set's layout, as the engine has it ("" for bars that
    came in an IFC file)."""
    return next(iter(bars.set["layout"]), "") if bars.set else ""


def _is_main(bars: BarSet) -> bool:
    return layout_of(bars) == "Longitudinal"


def _is_stirrup(bars: BarSet) -> bool:
    """What goes round all the bars; those of a column may be drawn."""
    return layout_of(bars) == "Stirrups" or _drawn_as(bars, "hoop")


def _is_tie(bars: BarSet) -> bool:
    return layout_of(bars) == "Ties" or _drawn_as(bars, "tie") \
        or _drawn_as(bars, "free")


def _drawn_as(bars: BarSet, use: str) -> bool:
    return layout_of(bars) == "Drawn" and bars.set.get("partition") == use


@dataclass(frozen=True)
class Line:
    """A straight run of a bar along its piece: where it stands across it
    (``v`` and ``z``; in a column its two plan coordinates), from where to
    where, and the leg bent at each end."""

    v: float
    z: float
    start: float
    end: float
    legs: tuple
    diameter: float
    steel: str
    length: float
    layout: str
    #: Whether a design says where it starts and ends, or the engine does by
    #: what holds the piece.
    placed: bool = False


def _lines(member, sets: list[BarSet], axis: int = 0) -> list[Line]:
    """The runs of the bars of ``sets`` along the coordinate ``axis`` of the
    piece."""
    out = []
    across = [k for k in range(3) if k != axis]
    for bars in sets:
        for bar in bars.bars:
            points = member.local(bar.points)
            step = np.linalg.norm(np.diff(points, axis=0), axis=1)
            if not len(step):
                continue
            k = int(step.argmax())
            a, b = points[k], points[k + 1]
            legs = [float(step[:k].sum()), float(step[k + 1:].sum())]
            if a[axis] > b[axis]:
                a, b, legs = b, a, legs[::-1]
            v, z = ((a + b) / 2)[across]
            out.append(Line(float(v), float(z), float(a[axis]),
                            float(b[axis]), tuple(legs), bars.diameter,
                            bars.grade, bar.length, layout_of(bars),
                            bool((bars.set or {}).get("placement"))))
    return out


def main_lines(m: Column, sets: list[BarSet]) -> list[Line]:
    """The runs of the vertical bars of a column, up from its base."""
    return _lines(m, sets, axis=2)


def stirrup_legs(m: Beam, s: BarSet) -> tuple[dict, float]:
    """The legs of the stirrups of a set at each place along the beam, and
    the most there is from one to the next across it."""
    cuts: dict = {}
    for b in s.bars:
        points = m.local(b.points)
        cuts.setdefault(round(float(points[:, 0].mean()), 3), []).append(
            (float(points[:, 1].min()), float(points[:, 1].max())))
    if not cuts:
        return {}, 0.0
    sides = sorted({round(v, 3) for loop in cuts[min(cuts)] for v in loop})
    return {u: 2 * len(loops) for u, loops in cuts.items()}, max(
        (b - a for a, b in zip(sides, sides[1:])), default=0.0)


def _places(lines: list[Line]) -> list[list[Line]]:
    """``lines`` gathered by where they stand across the piece."""
    out: list[list[Line]] = []
    for line in lines:
        for group in out:
            if abs(group[0].v - line.v) < _LINE and abs(
                    group[0].z - line.z) < _LINE:
                group.append(line)
                break
        else:
            out.append([line])
    return out


#: Two bars of one line farther apart than this are not one bar cut.
_CUT = .05


def _laps(places: list[list[Line]]) -> list[tuple[float, float, Line]]:
    """``(from, to, the thinner bar)`` of the laps of each line of bars."""
    out = []
    for group in places:
        group = sorted(group, key=lambda b: b.start)
        for a, b in zip(group, group[1:]):
            if b.start > a.end + _CUT:
                continue
            thin = min(a, b, key=lambda bar: bar.diameter)
            out.append((b.start, max(a.end, b.start), thin))
    return out


def _steel_area(places, at: float) -> float:
    """The steel that crosses ``at``, each line of bars once."""
    return sum(max((code.area(b.diameter) for b in group
                    if b.start - 1e-9 <= at <= b.end + 1e-9), default=0.0)
               for group in places)


def _gaps(stations, low: float, high: float) -> float:
    """The largest distance between the ``stations`` from ``low`` to
    ``high``, that from each end to the nearest one counted."""
    at = sorted({round(s, 4) for s in stations})
    if not at:
        return high - low
    return max([b - a for a, b in zip(at, at[1:])]
               + [at[0] - low, high - at[-1]])


def _room(clear: float, lapped: float, limit: float, clause: str,
          over: bool = True) -> Check:
    """The clear distance between two bars side by side; ``lapped`` is what
    a lap laid beside them takes (0 without one). Where that is not enough
    the second bar goes over the first, when nothing lies there
    (``over``)."""
    note = ""
    if lapped and clear >= limit - SAME:
        if clear - lapped >= limit - SAME or not over:
            clear, note = clear - lapped, tr("in the lap")
        else:
            note = tr("in the lap, one bar over the other")
    return compared("Clear distance between bars", clause, clear, limit,
                    note=note)


def _mm(value: float) -> str:
    return localized(f"{value * 1000:.1f}".rstrip("0").rstrip(".")) + " mm"


# ---- what every piece has ---------------------------------------------------------

def _grade(member: Member, criteria: Criteria) -> Check:
    if member.kind == "pile":
        return Check("Class of the concrete", "", UNVERIFIED, unit="MPa",
                     note=tr("it hangs on the kind of pile (NBR 6122, Table "
                             "4)"))
    concrete = criteria.concrete(member.group, member.id)
    return compared("Class of the concrete", "Table 7.1", concrete.fck,
                    code.LEAST_GRADE[criteria.exposure(
                        member.group, member.id)] * code.MPA, unit="MPa")


def _cover(value: float, member: Member, criteria: Criteria,
           least: float | None = None, name: str = "Cover") -> Check:
    return compared(name, "7.4.7", value, criteria.cover(
        member.group, member.id) if least is None else least, fix="cover")


def _stock(sets: list[BarSet], criteria: Criteria) -> list[Check]:
    longest = max((b.length for s in sets for b in s.bars), default=None)
    return [] if longest is None else [compared(
        "Longest bar", "", longest, criteria["stock"], False, fix="lap")]


def _hooks(stirrups: list[BarSet]) -> list[Check]:
    """The hooks that close the stirrups (9.4.6.1)."""
    out = []
    for bars in stirrups:
        if layout_of(bars) == "Drawn":    # with those of the code
            continue
        hooks = next(iter(bars.set["layout"].values())).get("hooks")
        if hooks is None:
            return [Check("Hooks of the stirrups", "9.4.6.1", FAIL,
                          note=tr("closed without hooks"), fix="hooks")]
        tail = max(hooks["tail"] * bars.diameter, .05)
        right = hooks["angle"] < 135 - 1e-6
        if right and bars.grade == "CA-25":
            return [Check("Hooks of the stirrups", "9.4.6.1", FAIL, note=tr(
                "smooth bars take no hooks at a right angle"))]
        out.append(compared("Hooks of the stirrups", "9.4.6.1", tail,
                            code.stirrup_tail(bars.diameter,
                                              hooks["angle"]),
                            unit="cm", slack=1e-4, fix="hooks", note=tr(
                                "at a right angle, only of ribbed bars")
                            if right else ""))
    return _worst(out)


def _worst(checks: list[Check]) -> list[Check]:
    """Of the same verification done in several places, the worst: the one
    that failed, or the nearest to its limit."""
    if not checks:
        return []
    order = (FAIL, FORCE, UNVERIFIED, PASS)

    def room(c: Check) -> float:
        if c.value is None or not c.limit:
            return 0.0
        return c.value / c.limit if c.least else (
            c.limit / c.value if c.value else math.inf)
    return [min(checks, key=lambda c: (order.index(c.result), room(c)))]


def _worst_of_each(checks: list[Check]) -> list[Check]:
    named: dict = {}
    for c in checks:
        named.setdefault(c.name, []).append(c)
    return [c for same in named.values() for c in _worst(same)]


STRENGTH = Check("Strength (bending, axial force and shear)", "17", FORCE,
                 unit="")


# ---- columns -------------------------------------------------------------------

def fits_in(high: Column, spot, cover: float) -> bool:
    """Whether a bar of another column at ``spot`` (model, in plan) lies
    inside the section of the column ``high``, the ``cover`` clear."""
    v, z = high.local((*spot, 0.0))[0][:2]
    if high.round:
        return math.hypot(v, z) <= high.size[0] / 2 - cover + SAME
    return (abs(v) <= high.size[0] / 2 - cover + SAME
            and abs(z) <= high.size[1] / 2 - cover + SAME)


def _model(m: Column, bar: Line) -> tuple[float, float]:
    """Where a bar of a column stands in plan, in the model."""
    c, s = math.cos(m.turn), math.sin(m.turn)
    return (m.at[0] + bar.v * c - bar.z * s, m.at[1] + bar.v * s + bar.z * c)


def goes_up(high: Column, m: Column, bar: Line, cover: float) -> bool:
    """Whether a bar of ``m`` comes up inside the stirrups of the column
    ``high``, whose cover is ``cover``."""
    return fits_in(high, _model(m, bar), cover + .005 + bar.diameter / 2
                   - .0015)


def aside(high: Column, m: Column, bar: Line, others) -> float:
    """What the lap of a bar of ``m`` with the nearest of ``others``, the
    bars of ``high``, is longer by: their clear distance when it is over four
    diameters (9.5.2.2.2)."""
    v, z = high.local((*_model(m, bar), 0.0))[0][:2]
    near = min(others, key=lambda o: math.hypot(o.v - v, o.z - z))
    clear = math.hypot(near.v - v, near.z - z) - (
        near.diameter + bar.diameter) / 2
    return clear if clear > 4 * min(near.diameter, bar.diameter) else 0.0


def _into_next(m: Column, lines, tip, above, starters, criteria) -> list:
    """How its bars go on into the column that stands on it: by themselves,
    or by starter bars of that one that come down into it."""
    name = "Main bars into the column above"
    if starters:
        deep = m.height - max(b.start for b in starters)
        thick = max(starters, key=lambda b: b.diameter)
        return [compared(name, "9.4.2.4", deep, code.basic_anchorage(
            criteria.concrete(m.group, m.id), thick.steel, thick.diameter,
            True), note=tr("by starter bars of the column above"),
            fix="starters")]
    if not all(any(goes_up(high, m, b, criteria.cover(high.group, high.id))
                   for high in above) for b in lines):
        return [Check(name, "9.5.2.3", FAIL, note=tr(
            "they do not fit in the section above: starter bars of that "
            "column, or bent ones"), fix="starters")]
    return [compared(name, "9.5.2.3", -tip, .20, fix="lap")]


def _column(m: Column, sets, criteria: Criteria, below, above=(),
            starters=(), stands: bool = False) -> list[Check]:
    """``below``: the bars of the columns under it that run up into it, and
    ``stands`` whether there are such columns; ``above``: the columns that
    stand on it, and ``starters`` the bars of theirs that come down into
    it."""
    main = [s for s in sets if _is_main(s)]
    stirrups = [s for s in sets if _is_stirrup(s)]
    ties = [s for s in sets if _is_tie(s)]
    side, long_side = min(m.size), max(m.size)
    cm = localized(f"{code.thin_column(side):.2f}")
    out = [
        compared("Least side of the column", "13.2.3", side,
                 code.COLUMN_THIN, note=tr(
                     "the forces are multiplied by {factor} (Table 13.1)",
                     factor=cm) if code.COLUMN_THIN - 1e-6 <= side
                 < code.COLUMN_SIDE - 1e-6 else ""),
        compared("Section of the column", "13.2.3", m.area,
                 code.COLUMN_AREA, unit="cm²", slack=1e-6)]
    if long_side > code.COLUMN_WALL * side + 1e-6:
        out.append(Check("Column wider than five times its side", "18.5",
                         UNVERIFIED, long_side / side, code.COLUMN_WALL,
                         False, "", note=tr("it is a wall for the code: its "
                                            "own rules come with the design "
                                            "of columns")))
    if not main:
        return out + [Check("Main bars", "17.3.5.3.1", FAIL, 0.0,
                            code.COLUMN_LEAST * m.area, unit="cm²",
                            note=tr("no main bars"))]
    lines = _lines(m, main, axis=2)
    places = _places(lines)
    thick = max(b.diameter for b in lines)
    thin = min(b.diameter for b in lines)
    height = m.height
    # The least steel is that of the emptiest section out of its ends.
    cuts = sorted({b.start for b in lines} | {b.end for b in lines}
                  | {.1, height - .1})
    middles = [(a + b) / 2 for a, b in zip(cuts, cuts[1:])
               if .1 - 1e-6 <= a and b <= height - .1 + 1e-6] or [height / 2]
    area = min(_steel_area(places, z) for z in middles)
    # The most, with the laps: every bar there, those from below too.
    every = lines + [b for b in below if b.end > .05]
    most = max(sum(code.area(b.diameter) for b in every
                   if b.start <= z <= b.end)
               for z in [*middles, .02])
    stirrup = min((s.diameter for s in stirrups), default=.005)
    out += [
        compared("Diameter of the main bars", "18.4.2.1", thin, .010,
                 unit="mm", slack=1e-5),
        compared("Thickest main bar (side / 8)", "18.4.2.1", thick, side / 8,
                 False, "mm", slack=1e-5),
        compared("Least main steel (0.4 %)", "17.3.5.3.1", area,
                 code.COLUMN_LEAST * m.area, unit="cm²", slack=1e-6),
        Check("Least main steel by the axial force", "17.3.5.3.1", FORCE,
              area, unit="cm²"),
        compared("Most main steel, laps counted (8 %)", "17.3.5.3.2", most,
                 code.COLUMN_MOST * m.area, False, "cm²", slack=1e-6)]
    spots = np.array([(g[0].v, g[0].z) for g in places])
    out += _around(m, spots, thick, stirrup, criteria,
                   bool(below) or len(lines) > len(places))
    out += _column_stirrups(m, places, stirrups, ties, criteria)
    # The cover, of what lies nearest to a face.
    if m.round:
        def deep(p, d):
            return m.size[0] / 2 - np.hypot(p[:, 0], p[:, 1]) - d / 2
    else:
        def deep(p, d):
            return np.minimum(m.size[0] / 2 - abs(p[:, 0]),
                              m.size[1] / 2 - abs(p[:, 1])) - d / 2
    cover = min(float(deep(m.local(b.points), s.diameter).min())
                for s in main + stirrups for b in s.bars)
    out.append(_cover(cover, m, criteria))
    own = min(float(deep(m.local(b.points), s.diameter).min())
              for s in main for b in s.bars)
    out.append(compared("Cover of the main bars (their diameter)", "7.4.7.5",
                        own, thick, fix="cover"))
    tip = m.height - max(b.end for b in lines)
    if above:
        out += _into_next(m, lines, tip, above, starters, criteria)
    else:
        out.append(compared("Cover at the top of the main bars", "7.4.7",
                            tip, criteria.cover(m.group, m.id), fix="lap"))
    own = [b for b in lines if b.start < -.05]
    if own:
        rest = _steel_area(_places([b for b in lines if b.start >= -.05]),
                           .10)
        out.append(compared(
            "Starter bars against the main ones", "17.3.5.3.1",
            _steel_area(_places(own), 0.0), rest, unit="cm²", slack=1e-6,
            otherwise=FORCE, fix="starters"))
    drawn = [b for s in sets if _drawn_as(s, "starter") for b in _lines(
        m, [s], axis=2)]
    if not stands and drawn:
        # They lap with the main bars as those of a lift below would.
        out.append(compared(
            "Starter bars against the main ones", "17.3.5.3.1", sum(
                code.area(b.diameter) for b in drawn), _steel_area(
                    places, .10), unit="cm²", slack=1e-6))
        below = [*below, *drawn]
        d = max(b.diameter for b in drawn)
        # Pressed, they are held with no hook, by as much of their steel as is
        # asked for there, which the design of the foundation knows (9.4.2.1,
        # 9.4.2.5).
        lb = code.basic_anchorage(criteria.concrete("foundation"),
                                  drawn[0].steel, d, True)
        into = -min(b.start for b in drawn)
        name = "Bars of the column held in the foundation"
        if code.anchorage(lb, d, used=0.0) - 5e-3 <= into < lb - 5e-3:
            out.append(Check(name, "22.6.4.1.2", UNVERIFIED, into, lb,
                             note=tr("less serves when not all of their steel "
                                     "is asked for: the calculation says")))
        else:
            out.append(compared(name, "22.6.4.1.2", into, lb, slack=5e-3))
    elif not stands:
        out.append(Check(
            "Starter bars at the base of the column", "9.5.2.3", UNVERIFIED,
            note=tr("they come with the design of the foundation")))
    out += _column_laps(m, places, below, criteria)
    return out + [STRENGTH]


def _around(m: Column, spots, thick, stirrup, criteria, lapped) -> list:
    """How the bars stand around the section."""
    out = []
    if m.round:
        out.append(compared("Bars around a round column", "18.4.2.2",
                            float(len(spots)), 6.0, unit="n"))
        order = np.argsort(np.arctan2(spots[:, 1], spots[:, 0]))
    else:
        # A bar at a corner is near both of its sides.
        reach = criteria.cover(m.group, m.id) + stirrup + thick + .02
        near = [(m.size[0] / 2 - abs(v) < reach
                 and m.size[1] / 2 - abs(z) < reach) for v, z in spots]
        corners = len({(v > 0, z > 0) for (v, z), n in zip(spots, near) if n})
        out.append(compared("A bar at each corner", "18.4.2.2",
                            float(corners), 4.0, unit="n"))
        w, d = m.size[0] / 2, m.size[1] / 2

        def along(p) -> float:
            """Its place on the way round the section."""
            x, y = p
            side = int(np.argmin((d + y, w - x, d - y, w + x)))
            return (x + w, 2 * w + y + d, 2 * w + 2 * d + w - x,
                    4 * w + 2 * d + d - y)[side]
        order = np.argsort([along(p) for p in spots])
    ring = spots[order]
    if len(ring) < 2:
        return out
    apart = np.linalg.norm(ring - np.roll(ring, -1, 0), axis=1)
    # Where they are lapped, two bars stand at each place.
    out += [
        _room(float(apart.min()) - thick, thick if lapped else 0.0,
              code.clear_between(thick, criteria.aggregate(m.group, m.id)), "18.4.2.2"),
        compared("Distance between bars", "18.4.2.2", float(apart.max()),
                 code.column_apart(min(m.size)), False)]
    return out


def _column_stirrups(m: Column, places, stirrups, ties, criteria) -> list:
    if not stirrups:
        return [Check("Stirrups", "18.4.3", FAIL, note=tr("no stirrups"))]
    thin = min(g[0].diameter for g in places)
    thick = max(g[0].diameter for g in places)
    steel = places[0][0].steel
    least = min(s.diameter for s in stirrups)
    at = [float(m.local(b.points)[:, 2].mean()) for s in stirrups
          for b in s.bars]
    apart = _gaps(at, 0.0, m.height)
    most = code.column_stirrups(min(m.size), thin, steel)
    note = ""
    # A thinner one, of the same steel, may stand nearer (18.4.3).
    if least < thick / 4 - 1e-6 and least >= .005 - 1e-6 and all(
            s.grade == steel for s in stirrups):
        most = min(most, 90000 * (least * 1000) ** 2 / (thick * 1000)
                   / (code.YIELD[steel] / code.MPA) / 1000)
        note = tr("thinner than a quarter of the main bar: they stand nearer")
    out = [
        compared("Diameter of the stirrups", "18.4.3", least,
                 .005 if note else max(.005, thick / 4), unit="mm",
                 slack=1e-5),
        compared("Distance between stirrups", "18.4.3", apart, most, False,
                 note=note, fix="stirrups")]
    out += _hooks(stirrups)
    if m.round:
        return out
    # Held against buckling: at a corner, near one, or by a tie (18.2.4).
    spots = np.array([(g[0].v, g[0].z, code.area(g[0].diameter))
                      for g in places])
    loose = int((~column_ties.holds(
        [s for some in shapes_in(m, stirrups + ties).values() for s in some],
        spots, code.buckling_reach(least))).sum())
    out.append(compared("Bars not held against buckling", "18.2.4",
                        float(loose), 0.0, False, "n", note=tr(
                            "add ties") if loose else ""))
    if ties:
        at = [float(m.local(b.points)[:, 2].mean()) for s in ties
              for b in s.bars]
        out.append(compared("Distance between ties", "18.2.4", _gaps(
            at, 0.0, m.height), most, False, fix="stirrups"))
    return out


def shapes_in(m: Column, sets) -> dict:
    """What goes round the bars of a column, by height."""
    out: dict = {}
    for s in sets:
        for b in s.bars:
            p = m.local(b.points)
            shape = column_ties.read(p, b.closed)
            out.setdefault(round(float(p[:, 2].mean()), 2), {})[
                tuple(np.round(np.ravel(shape.points), 3))] = shape
    return {z: list(v.values()) for z, v in out.items()}


def _column_laps(m: Column, places, below, criteria) -> list:
    """The laps in it, and with the bars that come up from below."""
    concrete = criteria.concrete(m.group, m.id)
    found = [(b - a, thin, "starters" if a < .05 and any(
        x.placed for g in places for x in g) else "lap")
        for a, b, thin in _laps(places)]
    out = []
    for bar in below:
        if not fits_in(m, _model(m, bar), 0.0):
            out.append(Check("Laps of the main bars", "9.5.2.2", FAIL,
                             note=tr("the bars of the column below come up "
                                     "outside this section")))
            continue
        mine = min(places, key=lambda g: math.hypot(g[0].v - bar.v,
                                                    g[0].z - bar.z))
        start = min(b.start for b in mine)
        thin = min(bar, mine[0], key=lambda b: b.diameter)
        # Farther than four diameters apart, the distance is added
        # (9.5.2.2.2).
        clear = math.hypot(mine[0].v - bar.v, mine[0].z - bar.z) - (
            bar.diameter + mine[0].diameter) / 2
        found.append((bar.end - start - (
            clear if clear > 4 * thin.diameter else 0.0), thin, ""))
    for length, bar, fix in found:
        if bar.diameter > code.MOST_LAPPED + 1e-6:
            out.append(Check("Bars that may be lapped", "9.5.2", FAIL,
                             bar.diameter, code.MOST_LAPPED, False, "mm"))
            continue
        lb = code.basic_anchorage(concrete, bar.steel, bar.diameter, True)
        full = code.compression_lap(lb, bar.diameter)
        eased = criteria["column"]["short"]
        pressed = code.compression_lap(lb, bar.diameter, 0.0) if eased \
            else full
        pulled = code.tension_lap(lb, bar.diameter, 1.0)
        if length < pulled - 5e-4:
            out.append(compared(
                "Laps of the main bars", "9.5.2.3", length, pressed,
                note=tr("enough for bars in compression; in tension, {most}",
                        most=localized(f"{pulled * 100:.0f} cm")),
                fix=fix))
            if out[-1].result == PASS:
                out[-1] = replace(out[-1], result=FORCE, wants=pulled,
                                  full=full if eased else 0.0)
        else:
            out.append(compared("Laps of the main bars", "9.5.2.2", length,
                                pulled))
    return _worst(out)


# ---- beams ---------------------------------------------------------------------

def _beam(m: Beam, sets, criteria: Criteria, beyond,
          carries: bool = False, through=()) -> list[Check]:
    """``beyond``: for each end, the main bars of the beams that carry on
    from it, in this one's own coordinates; ``carries``: whether other beams
    rest on it; ``through``: the bars of those that go by the middle of a
    span of this one."""
    main = [s for s in sets if _is_main(s)]
    stirrups = [s for s in sets if _is_stirrup(s)]
    concrete = criteria.concrete(m.group, m.id)
    spans = m.spans
    out = [compared(
        "Width of the beam", "13.2.2", m.width, code.BEAM_WIDTH,
        otherwise=UNVERIFIED if m.width >= code.BEAM_THIN - 1e-6 else FAIL,
        note=tr("under 12 cm only in exceptional cases")
        if m.width < code.BEAM_WIDTH - 1e-6 else "")]
    if None in m.supports:
        out.append(Check(
            "Supports of the beam", "", UNVERIFIED, unit="", note=tr(
                "no support found at one end: a cantilever, or a piece that "
                "is missing") if any(m.supports) else tr(
                "no support found at its ends")))
    lines = [*_lines(m, main), *through]
    if not lines:
        return out + [Check("Main bars", "17.3.5.2.1", FAIL, 0.0,
                            unit="cm²", note=tr("no main bars"))]
    low = [b for b in lines if b.z < m.height / 2]
    high = [b for b in lines if b.z >= m.height / 2]
    gross = m.width * m.height
    least = code.least_ratio(concrete, lines[0].steel) * gross
    under, over = _places(low), _places(high)
    over_all = _places(high + [b for bars in beyond for b in bars
                               if b.z >= m.height / 2])
    rows = []
    for span in spans:
        # Held at one end alone, it may hang: then the top is pulled.
        hangs = len(spans) == 1 and (span.supports[0] is None) != (
            span.supports[1] is None)
        rows.append(compared(
            "Least bottom steel at mid-span", "17.3.5.2.1", _steel_area(
                under, (span.start + span.end) / 2), least, unit="cm²",
            slack=1e-6, otherwise=FORCE if hangs else FAIL))
        for support, u in zip(span.supports, (span.start + .02,
                                              span.end - .02)):
            if support is None:
                continue
            # Over an inner support, and where it hangs, it is pulled for
            # sure.
            sure = hangs or support in m.inner or bool(
                support.next) or support.id in {s.id for s in m.inner}
            rows.append(compared(
                "Least top steel over the supports", "17.3.5.2.1",
                _steel_area(over_all, u), least, unit="cm²", slack=1e-6,
                otherwise=FAIL if sure else FORCE))
    most = max(_steel_area(_places(lines), u) for span in spans for u in (
        span.start + .02, (span.start + span.end) / 2, span.end - .02))
    out += _worst_of_each(rows)
    out.append(compared("Most main steel (4 %)", "17.3.5.2.4", most,
                        code.BEAM_MOST * gross, False, "cm²", slack=1e-6))
    d = m.height - (np.average([b.z for b in low]) if low else .05)
    out += _side_by_side(m, low, high, criteria)
    out += _beam_stirrups(m, lines, stirrups, float(d), concrete, any(
        layout_of(s) == "Girders" for s in sets))
    out += _skin(m, sets, lines, float(d))
    out += _beam_cover(m, sets, criteria)
    for bars, name in ((low, "bottom"), (high, "top")):
        out += _beam_laps(m, bars, name, stirrups, concrete)
    out += _beam_ends(m, low, high, concrete, criteria.cover(
        m.group, m.id), beyond)
    if m.crossed:
        out.append(Check(
            "Crossing with another beam", "", UNVERIFIED, float(
                len(m.crossed)), unit="n", note=tr(
                    "which one carries the other comes with the "
                    "calculation")))
    if carries:
        out.append(Check(
            "Hanging steel where other beams rest on it", "18.3.6", FORCE,
            unit="cm²"))
    return out + [STRENGTH]


def _side_by_side(m: Beam, low, high, criteria) -> list:
    """The clear distances between the bars of a layer, and between
    layers."""
    across, over = [], []
    for bars in (low, high):
        places = _places(bars)
        lapped = {id(g) for g in places if len(g) > 1}
        layers: list[list] = []
        for g in sorted(places, key=lambda g: g[0].z):
            if layers and abs(layers[-1][0][0].z - g[0].z) < .012:
                layers[-1].append(g)
            else:
                layers.append([g])
        for layer in layers:
            layer.sort(key=lambda g: g[0].v)
            for a, b in _neighbours(layer):
                # Where one of the two is lapped it takes twice its room.
                thick = max(a[0].diameter, b[0].diameter)
                across.append(_room(
                    b[0].v - a[0].v - (a[0].diameter + b[0].diameter) / 2,
                    thick if {id(a), id(b)} & lapped else 0.0,
                    code.clear_between(thick, criteria.aggregate(m.group, m.id)),
                    "18.3.2.2", len(layers) == 1))
        for one, other in zip(layers, layers[1:]):
            if not any(_together(a, b) for a in one for b in other):
                continue
            thick = max(g[0].diameter for g in one + other)
            gap = min(g[0].z - g[0].diameter / 2 for g in other) - max(
                g[0].z + g[0].diameter / 2 for g in one)
            over.append(compared(
                "Clear distance between layers", "18.3.2.2", gap,
                code.clear_between(thick, criteria.aggregate(m.group, m.id), True)))
    return _worst(across) + _worst(over)


def _together(a, b) -> bool:
    """Whether some bars of two places go side by side along the beam."""
    return any(min(p.end, q.end) - max(p.start, q.start) > .01
               for p in a for q in b)


def _neighbours(layer) -> list[tuple]:
    """Of the places of a layer in order, each with the next one that goes
    along with it."""
    out = []
    for k, a in enumerate(layer):
        b = next((g for g in layer[k + 1:] if _together(a, g)), None)
        if b is not None:
            out.append((a, b))
    return out


def _beam_stirrups(m: Beam, lines, stirrups, d, concrete,
                   girders: bool = False) -> list:
    if not stirrups:
        return [Check("Stirrups", "18.3.3.2", FAIL, note=tr(
            "no stirrups"))] if not girders else [Check(
                "Lattice girders in place of stirrups", "18.3.3.3.2", FORCE,
                unit="")]
    out, stations = [], {}
    legs_apart = []
    for s in stirrups:
        legs, apart = stirrup_legs(m, s)
        for u, n in legs.items():
            stations[u] = stations.get(u, 0.0) + n * code.area(
                s.diameter) * code.YIELD[s.grade]
        legs_apart.append(apart)
    least, wanted = [], .2 * concrete.fctm * m.width
    steel = code.YIELD[stirrups[0].grade]
    for span in m.spans:
        at = [u for u in sorted(stations)
              if span.start - 1e-6 <= u <= span.end + 1e-6]
        # Several sets one between another work together.
        least += [compared(
            "Least stirrups", "17.4.1.1.1",
            (stations[a] + stations[b]) / 2 / (b - a) / steel,
            wanted / steel, unit="cm²/m", slack=1e-7, fix="stirrups")
            for a, b in zip(at, at[1:]) if b - a > .005]
    apart = max(_gaps([u for u in stations if span.start - 1e-6 <= u
                       <= span.end + 1e-6], span.start, span.end)
                for span in m.spans)
    most, tight = code.beam_stirrups(d), code.beam_stirrups(d, True)
    if tight + 5e-4 < apart <= most + 5e-4:
        out.append(Check("Distance between stirrups", "18.3.3.2", FORCE,
                         apart, most, False, note=tr(
                             "with much shear, {most}", most=localized(
                                 f"{tight * 100:.1f} cm"))))
    else:
        out.append(compared("Distance between stirrups", "18.3.3.2", apart,
                            most, False, fix="stirrups"))
    wide = max(legs_apart)
    most, tight = code.beam_legs(d), code.beam_legs(d, True)
    if tight + 5e-4 < wide <= most + 5e-4:
        out.append(Check("Distance between legs of the stirrups", "18.3.3.2",
                         FORCE, wide, most, False, note=tr(
                             "with much shear, {most}", most=localized(
                                 f"{tight * 100:.1f} cm"))))
    else:
        out.append(compared("Distance between legs of the stirrups",
                            "18.3.3.2", wide, most, False, fix="legs"))
    thin = min(s.diameter for s in stirrups)
    thick = max(s.diameter for s in stirrups)
    out += _worst(least)
    out += [
        compared("Diameter of the stirrups", "18.3.3.2", thin, .005,
                 unit="mm", slack=1e-5),
        compared("Thickest stirrup (width / 10)", "18.3.3.2", thick,
                 m.width / 10, False, "mm", slack=1e-5),
        compared("Bars at the corners of the stirrups", "18.3.3.2",
                 min(b.diameter for b in lines), thick, unit="mm",
                 slack=1e-5)]
    return out + _hooks(stirrups)


def _skin(m: Beam, sets, lines, d) -> list:
    """The bars on the sides of a deep beam."""
    if m.height <= code.BEAM_SKIN + 1e-6:
        return []
    skin = _lines(m, [s for s in sets if layout_of(s) == "Sides"])
    out, apart = [], min(d / 3, code.SKIN_APART)
    for u in {u for span in m.spans for u in (
            span.start + .1, (span.start + span.end) / 2, span.end - .1)}:
        there = [b for b in skin if b.start <= u <= b.end]
        for side in (-1, 1):
            face = [b for b in there if b.v * side > 0]
            out.append(compared(
                "Skin bars on each face", "17.3.5.2.3",
                sum(code.area(b.diameter) for b in {
                    round(b.z, 3): b for b in face}.values()),
                code.least_skin(m.width, m.height), unit="cm²", slack=1e-7))
            heights = sorted({round(b.z, 3) for b in face}
                             | {round(b.z, 3) for b in lines
                                if b.v * side > 0 or abs(b.v) < .01})
            for a, b in zip(heights, heights[1:]):
                # Half way up on, it is drawn in only when the forces ask.
                out.append(compared(
                    "Distance between skin bars", "18.3.5", b - a, apart,
                    False, otherwise=FAIL if a < m.height / 2 else FORCE))
    return _worst_of_each(out)


def _beam_cover(m: Beam, sets, criteria) -> list:
    out, own = [], []
    first, last = m.clear
    for s in sets:
        for b in s.bars:
            p = m.local(b.points)
            if len(p) == 2 or b.closed:
                inside = p
            else:                            # its run, not its bent ends
                k = int(np.linalg.norm(np.diff(p, axis=0), axis=1).argmax())
                inside = p[k:k + 2]
            deep = min(float((m.width / 2 - abs(inside[:, 1])).min()),
                       float(inside[:, 2].min()),
                       float((m.height - inside[:, 2]).min())
                       ) - s.diameter / 2
            out.append(deep)
            if _is_main(s):
                own.append(compared(
                    "Cover of the main bars (their diameter)", "7.4.7.5",
                    deep, s.diameter, fix="cover"))
    found = [_cover(min(out), m, criteria)] + _worst(own)
    # At a free end, and at the far face of a support.
    past = []
    for end, support in enumerate(m.supports):
        for bar in _lines(m, [s for s in sets if _is_main(s)]):
            tip, way = (bar.end, 1) if end else (bar.start, -1)
            near, face, inside = support.faces(bar.v) if support else (
                None, m.long if end else 0.0, True)
            if m.meets[end] or support and (
                    support.kind == "other" or support.next or not inside or (near - tip) * way > 0):
                continue
            edge = bar.diameter / 2 if bar.legs[end] else 0.0
            past.append((face - tip) * way - edge)
    if past:
        found.append(compared(
            "Cover at the ends of the bars", "7.4.7", min(past),
            criteria.cover(m.group, m.id), fix="cover"))
    return found


def lap_zones(a: float, b: float, bar: Line, share: float) -> tuple:
    """Where the stirrups across a lap from ``a`` to ``b`` stand, and the
    force each zone takes, one leg of each counted (9.5.2.4.1)."""
    pull = code.area(bar.diameter) * code.fyd(bar.steel)
    if bar.diameter < .016 - 1e-6 and share < .25 - 1e-6:
        return [(a, b)], .25 * pull       # 9.4.2.6.1, along all of it
    third = (b - a) / 3
    return [(a, a + third), (b - third, b)], .5 * pull


def beam_laps(m: Beam, sets) -> list[tuple[float, float, Line, float]]:
    """The laps of the main bars of a beam: from, to, the thinner bar and
    the part of the bars of its face lapped there."""
    lines = _lines(m, [s for s in sets if _is_main(s)])
    out = []
    for face in (True, False):
        places = _places([b for b in lines if (b.z < m.height / 2) == face])
        laps = _true_laps(m, places)
        share = code.lapped_share([(a, b) for a, b, _ in laps], len(places))
        out += [(a, b, bar, share) for a, b, bar in laps]
    return out


def stirrup_places(m: Beam, sets) -> list[tuple[float, float]]:
    """Where the stirrups of a beam stand along it, with the force a leg of
    each takes."""
    return sorted((x, code.area(s.diameter) * code.fyd(s.grade))
                  for s in sets if _is_stirrup(s)
                  for x in {round(float(m.local(c.points)[:, 0].mean()), 3)
                            for c in s.bars})


def _lap_steel(m: Beam, a, b, bar, share, places) -> list:
    """The stirrups across a lap (9.5.2.4.1)."""
    zones, pull = lap_zones(a, b, bar, share)
    got = [sum(f for x, f in places if low - 1e-6 <= x <= high + 1e-6)
           for low, high in zones]
    steel = code.fyd(bar.steel)
    return [compared("Stirrups across the laps", "9.5.2.4.1",
                     min(got) / steel, pull / steel, unit="cm²", slack=1e-7,
                     fix="lap_steel")]


def _true_laps(m: Beam, places) -> list:
    """The laps of the bars of a beam: not the bottom ones of two spans that
    a design ends a little past the middle of the support between them, each
    held there by itself (18.3.2.4.1)."""
    return [lap for lap in _laps(places) if not (
        lap[2].placed and lap[2].z < m.height / 2
        and lap[1] - lap[0] < 15 * lap[2].diameter and any(
            s.near - .01 <= lap[0] and lap[1] <= s.far + .01
            for s in m.inner))]


def _beam_laps(m: Beam, bars, name, stirrups, concrete) -> list:
    places = _places(bars)
    laps = _true_laps(m, places)
    if not laps:
        return []
    share = code.lapped_share([(a, b) for a, b, _ in laps], len(places))
    title = ("Laps of the bottom bars" if name == "bottom"
             else "Laps of the top bars")
    held = stirrup_places(m, stirrups)
    out, across = [], []
    for a, b, bar in laps:
        if bar.diameter > code.MOST_LAPPED + 1e-6:
            return [Check("Bars that may be lapped", "9.5.2", FAIL,
                          bar.diameter, code.MOST_LAPPED, False, "mm")]
        good = code.good_bond(m.height, bar.z)
        lb = code.basic_anchorage(concrete, bar.steel,
                                  bar.diameter, good)
        out.append(compared(
            title, "9.5.2.2", b - a, code.tension_lap(lb, bar.diameter,
                                                      share),
            note=tr("{share} % of the bars lapped in the section",
                    share=f"{share * 100:.0f}"), fix="lap"))
        across += _lap_steel(m, a, b, bar, share, held)
    out = _worst(out) + _worst(across)
    layers = {round(g[0].z / .012) for g in places}
    if len(layers) > 1:
        out.append(compared("Bars lapped in one section", "Table 9.3",
                            share, .5, False, "%"))
    return out


def _beam_ends(m: Beam, low, high, concrete, cover, beyond) -> list:
    """How the bars end at the supports (18.3.2.4)."""
    out, spans = [], m.spans
    for k, span in enumerate(spans):
        middle = (span.start + span.end) / 2
        whole = _steel_area(_places(low), middle)
        for end, support in enumerate(span.supports):
            if support is None:
                continue
            last = (k == len(spans) - 1) if end else k == 0
            way = 1 if end else -1
            for bars, name in ((low, "bottom"), (high, "top")):
                # Of each line, the piece that goes farthest that way, of
                # those of this span.
                near = [max(g, key=lambda b: (b.end if end else -b.start))
                        for g in _places([b for b in bars if b.start
                                          < span.end and b.end
                                          > span.start])]
                if support.kind == "other":
                    out.append(Check(
                        "Anchorage of the bottom bars" if name == "bottom"
                        else "Anchorage of the top bars", "18.3.2.4.1",
                        UNVERIFIED, note=tr(
                            "the support is not of concrete: it takes a "
                            "connection")))
                    continue
                if name == "bottom":
                    out += _carried_to(m, near, end, support, whole,
                                       None in span.supports)
                if name == "top" and support.next and last:
                    out += _carried_on(m, near, end, support, beyond[end],
                                       concrete)
                    continue
                for b in near:
                    into, room, inside = _goes_in(b, end, support, way)
                    if into <= 5e-4 or (not last and into > room):
                        continue          # cut before it, or goes over it
                    out += _anchored(m, b, name, end, support, last, into,
                                     room - cover - b.diameter / 2, inside,
                                     concrete)
    return _worst_of_each(out)


def _farther() -> str:
    return tr("draw the beam up to the far face of the wall: its bars go as "
              "far as it does")


def _goes_in(b: Line, end: int, support, way: int) -> tuple:
    """How far a bar goes past the face of a support, how deep that is on
    its line, and whether the line goes through it."""
    face, far, inside = support.faces(b.v)
    return (((b.end if end else b.start) - face) * way, abs(far - face),
            inside)


def _carried_to(m, near, end, support, whole, hangs) -> list:
    """How much of the bottom steel of the span goes into the support
    (18.3.2.4 c), which is for spans with a moment that pulls it: not where
    one ``hangs``."""
    way = 1 if end else -1
    there = [b for b in near if _goes_in(b, end, support, way)[0] > 5e-4]
    got = sum(code.area(b.diameter) for b in there)
    name = "Bottom steel carried into the supports"
    out = []
    if hangs and got < whole / 3 - 1e-7:
        out.append(Check(name, "18.3.2.4", FORCE, got, whole / 3, unit="cm²",
                         note=tr("only where the moment pulls the bottom of "
                                 "the span")))
    elif got < whole / 4 - 1e-7 and not all(
            _goes_in(b, end, support, way)[2] for b in near):
        out.append(Check(name, "18.3.2.4", UNVERIFIED, got, whole / 4,
                         unit="cm²", note=tr(
                             "the beam is wider than its support, and the "
                             "bar goes by it")))
    elif whole / 4 - 1e-7 <= got < whole / 3 - 1e-7:
        out.append(Check(name, "18.3.2.4", FORCE, got, whole / 3, unit="cm²",
                         note=tr("a quarter is enough where the moment over "
                                 "the support is large")))
    else:
        out.append(compared(
            name, "18.3.2.4", got, whole / 3 if got >= whole / 4 - 1e-7
            else whole / 4, unit="cm²", slack=1e-7,
            fix="" if all(b.placed for b in near) or not support.takes
            else "anchor", note="" if support.takes or got >= whole / 4 - 1e-7
            else _farther()))
    if len(there) < len(near):
        out.append(Check("Bars cut before the supports", "18.3.2.3", FORCE,
                         float(len(near) - len(there)), unit="n", note=tr(
                             "where they may be cut comes from the diagram "
                             "of moments")))
    return out


def _anchored(m, b, name, end, support, last, into, room, inside,
              concrete) -> list:
    """A bar that ends in a support (18.3.2.4.1)."""
    title = ("Anchorage of the bottom bars" if name == "bottom"
             else "Anchorage of the top bars")
    if not inside:
        return [Check(title, "18.3.2.4.1", UNVERIFIED, into, note=tr(
            "the beam is wider than its support, and the bar goes by it"))]
    lb = code.basic_anchorage(concrete, b.steel, b.diameter,
                              code.good_bond(m.height, b.z))
    way = 1 if end else -1
    tip = b.end if end else b.start
    # A hook helps with three diameters of concrete beside it (9.4.2.5),
    # and is one with its whole straight end (9.4.2.3).
    hooked = b.legs[end] >= code.hook_leg(b.steel, b.diameter) - 2e-3
    held = hooked and support.beside(tip - way * .01, b.v) - (
        b.diameter / 2) >= 3 * b.diameter - SAME
    whole = code.anchorage(lb, b.diameter, hook=held)
    over = bool(support.next) or not last
    least = 10 * b.diameter if over else (
        code.least_on_support(lb, b.diameter, b.steel) if hooked
        else max(.3 * lb, 10 * b.diameter, .10))
    if into >= whole - SAME:
        return [compared(title, "18.3.2.4.1", into, whole)]
    if into >= least - SAME:
        note = tr("the least is {least}", least=localized(
            f"{least * 100:.1f} cm"))
        if hooked and not held:
            note += "; " + tr("less than 3 diameters of concrete beside the "
                              "hook, which does not count")
        return [Check(title, "18.3.2.4.1", FORCE, into, whole, note=note)]
    if name == "top" and not over:
        # They are to be anchored where the beam is held against turning,
        # and only the forces say so (18.3.2.4 d).
        return [Check(title, "18.3.2.4", FORCE, into, least, note=tr(
            "needed where the moment is negative at the end support"))]
    fits = over or room >= least - SAME
    return [compared(title, "18.3.2.4.1", into, least, fix="anchor"
                     if fits and support.takes and not b.placed else "",
                     note=("" if support.takes else _farther()) if fits
                     else tr("it does not fit in the support: thinner bars, "
                             "or a deeper support"))]


def _carried_on(m, near, end, support, others, concrete) -> list:
    """The top bars over an inner support go on into the next beam's: they
    are pulled there."""
    out = []
    name = "Top bars over the inner supports"
    if not others:
        return [Check(name, "18.3.2.4", UNVERIFIED, note=tr(
            "the next beam has no bars yet"))] if near else []
    others = [o for o in others if o.z >= m.height / 2]
    way = 1 if end else -1
    for b in near:
        face, far, _inside = support.faces(b.v)
        tip = b.end if end else b.start
        if (tip - face) * way < -max(.5, 40 * b.diameter):
            continue                      # cut in the span, far from here
        lb = code.basic_anchorage(concrete, b.steel, b.diameter,
                                  code.good_bond(m.height, b.z))
        if (tip - far) * way >= lb - SAME:
            continue                      # it goes over and holds beyond
        if not others:
            out.append(Check(name, "18.3.2.4", FAIL, 0.0, note=tr(
                "the next beam has no top bars")))
            continue
        # Of the nearest line, the piece that comes to this support.
        other = min(others, key=lambda o: (
            round(math.hypot(o.v - b.v, o.z - b.z), 2),
            o.start if end else -o.end))
        if other.start - 1e-6 <= b.start and other.end >= b.end - 1e-6:
            continue
        thin = min(b, other, key=lambda bar: bar.diameter)
        lb = code.basic_anchorage(concrete, thin.steel, thin.diameter,
                                  code.good_bond(m.height, b.z))
        clear = math.hypot(other.v - b.v, other.z - b.z) - (
            b.diameter + other.diameter) / 2
        want = code.tension_lap(lb, thin.diameter, 1.0) + (
            clear if clear > 4 * thin.diameter else 0.0)
        lap = max((b.end - other.start) if end else (other.end - b.start),
                  0.0)
        # Bars of the next one that come over may do its work instead.
        come = any((face - (o.start if end else o.end)) * way
                   >= code.basic_anchorage(concrete, o.steel, o.diameter,
                                           False) - SAME for o in others)
        out.append(compared(
            name, "9.5.2.2", lap, want, otherwise=FORCE if come else FAIL,
            fix="" if b.placed or come else "anchor", note=tr(
                "the bars of the next beam come over: they may do instead")
            if come and lap < want - SAME else ""))
    return out


# ---- slabs ---------------------------------------------------------------------

def _slab_thickness(h: float) -> list[Check]:
    out = [compared("Thickness of the slab", "13.2.4.1", h,
                    code.SLAB_LEAST["floor"] if h >= code.SLAB_LEAST["roof"]
                    - 1e-6 else code.SLAB_LEAST["roof"],
                    otherwise=UNVERIFIED if h >= code.SLAB_LEAST["roof"]
                    - 1e-6 else FAIL,
                    note=tr("enough only for a roof") if
                    code.SLAB_LEAST["roof"] - 1e-6 <= h
                    < code.SLAB_LEAST["floor"] - 1e-6 else "")]
    if code.SLAB_LEAST["floor"] - 1e-6 <= h < code.SLAB_LEAST["flat"] - 1e-6:
        out.append(Check(
            "Thickness by the use of the slab", "13.2.4.1", UNVERIFIED, h,
            note=tr("cantilever 10 cm, cars 10 or 12 cm, without beams "
                    "16 cm: it hangs on the use, asked for in the loads")))
    return out


def _slab(m: Slab, sets, criteria: Criteria) -> list[Check]:
    h = m.thickness
    # What goes up from a raft into its columns is not of its layers.
    sets = [s for s in sets if s.set.get("partition") != "starter"]
    concrete = criteria.concrete(m.group, m.id)
    out = [] if m.kind == "raft" else _slab_thickness(h)
    if any(layout_of(s) in ("SlabRing", "SlabRadial", "") for s in sets):
        return out + _slab_cover(m, sets, criteria) + [Check(
            "Mesh of the slab", "20.1", UNVERIFIED, note=tr(
                "bars in rings, in rays or drawn one by one")), STRENGTH]
    meshes = [s for s in sets if layout_of(s) == "SlabStraight"]
    least = code.least_ratio(concrete, meshes[0].grade if meshes
                             else "CA-50") * h
    rows: list[Check] = []
    for top in (False, True):
        layer = [s for s in meshes
                 if s.set["layout"]["SlabStraight"]["top"] == top]
        rows += _layer(m, layer, top, least, h)
    for s in meshes:
        d = s.diameter
        rows.append(compared("Thickest bar (thickness / 8)", "20.1", d,
                             h / 8, False, "mm", slack=1e-5))
        rows.append(_room(
            s.set["layout"]["SlabStraight"]["spacing"] - d,
            d if _is_cut(s) else 0.0, code.clear_between(
                d, criteria.aggregate(m.group, m.id)), "18.3.2.2"))
    out += _worst_of_each(rows)
    if meshes:
        out += _slab_cover(m, sets, criteria) + _slab_laps(
            m, meshes, concrete)
    return out + [STRENGTH]


#: The directions of two sets this near are the same (degrees).
_SAME_WAY = 5.0


def _ways(layer) -> list[tuple[float, list]]:
    """The sets of a layer by their direction, in plan."""
    out: list = []
    for s in layer:
        angle = s.set["layout"]["SlabStraight"]["angle_deg"] % 180
        for way, some in out:
            if min(abs(way - angle), 180 - abs(way - angle)) <= _SAME_WAY:
                some.append(s)
                break
        else:
            out.append((angle, [s]))
    return out


def _within(m: Slab, edge: float) -> np.ndarray:
    """Points of the slab at least ``edge`` from its edges and openings, a
    dozen each way."""
    import shapely
    holes = [h for h in m.holes if len(h) > 2]
    area = shapely.Polygon(m.boundary).buffer(0)
    for hole in holes:
        area = area.difference(shapely.Polygon(hole).buffer(0))
    inside = area.buffer(-edge)
    if inside.is_empty:
        inside = area.buffer(-edge / 4)
    if inside.is_empty:
        return np.zeros((0, 2))
    x0, y0, x1, y1 = inside.bounds
    at = np.stack(np.meshgrid(np.linspace(x0, x1, 14)[1:-1],
                              np.linspace(y0, y1, 14)[1:-1]), -1).reshape(
                                  -1, 2)
    there = at[shapely.contains_xy(inside, at[:, 0], at[:, 1])]
    return there if len(there) else np.array(
        [inside.representative_point().coords[0]])


def _over(points: np.ndarray, way: float, some) -> tuple:
    """At each of ``points``, the steel a metre of the sets of one direction
    and how many bars a metre."""
    along = np.array((math.cos(math.radians(way)),
                      math.sin(math.radians(way))))
    left = np.array((-along[1], along[0]))
    u, v = points @ along, points @ left
    steel, many = np.zeros(len(points)), np.zeros(len(points))
    for s in some:
        spacing = s.set["layout"]["SlabStraight"]["spacing"]
        runs = np.array([(*sorted((float(b.points[k, :2] @ along)
                                   for k in _run(b))),
                          float(b.points[_run(b)[0], :2] @ left))
                         for b in s.bars])
        there = np.zeros(len(points), bool)
        for a, b, at in runs:
            there |= (abs(v - at) <= spacing / 2 + .002) & (
                u >= a - .001) & (u <= b + .001)
        steel += there * code.area(s.diameter) / spacing
        many += there / spacing
    return steel, many


def _run(bar) -> tuple[int, int]:
    """The two points of the longest stretch of a bar."""
    k = int(np.linalg.norm(np.diff(bar.points, axis=0), axis=1).argmax())
    return k, k + 1


def _layer(m: Slab, layer, top: bool, least: float, h: float) -> list:
    """The steel of the bottom or of the top of a slab, where it lies."""
    name = ("Least top steel of the slab" if top
            else "Least bottom steel of the slab")
    ways = _ways(layer)
    if not ways:
        return [Check(name, "Table 19.1", FORCE if top else FAIL, 0.0,
                      None if top else code.SLAB_TWO_WAY * least,
                      unit="cm²/m", note=tr("no top bars") if top
                      else tr("no bottom bars"))]
    out = []
    if not top and len(ways) < 2:
        out.append(Check(name, "Table 19.1", FAIL, 0.0,
                         max(code.SECONDARY_LEAST, .5 * least), unit="cm²/m",
                         note=tr("bars in one direction only")))
    points = _within(m, max(h, .15))
    two = code.SLAB_TWO_WAY * least
    second = max(code.SECONDARY_LEAST, .5 * least)
    for way, some in ways:
        steel, many = _over(points, way, some)
        there = many > 0
        if not there.any():
            out.append(Check(name, "Table 19.1", UNVERIFIED, unit="cm²/m",
                             note=tr("the bars could not be followed")))
            continue
        bare = 1 - there.mean()
        if not top and bare > 0:
            out.append(Check(name, "Table 19.1", FAIL, 0.0, second,
                             unit="cm²/m", note=tr(
                                 "{share} % of the slab without bars in one "
                                 "direction", share=max(round(bare * 100),
                                                        1))))
        area = float(steel[there].min())
        if two - 1e-7 <= area < least - 1e-7:
            out.append(Check(
                name, "Table 19.1", UNVERIFIED, area, least, unit="cm²/m",
                note=tr("enough only at an edge without a slab beyond")
                if top else tr("enough only for a slab in two directions")))
        elif not top and second - 1e-7 <= area < two - 1e-7:
            out.append(Check(
                name, "Table 19.1", UNVERIFIED, area, two, unit="cm²/m",
                note=tr("enough only for the secondary bars of a slab in one "
                        "direction")))
        else:
            out.append(compared(
                name, "Table 19.1", area, least if area >= least - 1e-7
                else two if top else second, unit="cm²/m", slack=1e-7))
        spacing = float(1 / many[there].min())
        main = code.slab_apart(h, max(s.diameter for s in some))
        title = "Distance between the bars of the mesh"
        if main + 5e-4 < spacing <= code.SECONDARY_APART + 5e-4:
            out.append(Check(title, "20.1", UNVERIFIED, spacing, main, False,
                             note=tr("only for secondary bars, up to 33 "
                                     "cm")))
        else:
            out.append(compared(
                title, "20.1", spacing, main if spacing <= main + 5e-4
                else code.SECONDARY_APART, False))
    return out


def _is_cut(s: BarSet) -> bool:
    """Whether any of its bars is made of lapped pieces."""
    return bool(_cuts(s))


def _cuts(s: BarSet) -> list:
    """The laps of a mesh: ``(from, to)`` along its bars, by their line."""
    angle = math.radians(s.set["layout"]["SlabStraight"]["angle_deg"])
    along = np.array((math.cos(angle), math.sin(angle)))
    lines: dict = {}
    for b in s.bars:
        p = b.points[:, :2]
        at = round(float(p[0] @ (-along[1], along[0])), 3)
        lines.setdefault(at, []).append(sorted((float(p[0] @ along),
                                                float(p[-1] @ along))))
    out = []
    for at, runs in lines.items():
        runs.sort()
        out += [(at, b[0], a[1]) for a, b in zip(runs, runs[1:])
                if a[1] > b[0]]
    return out


def _slab_cover(m: Slab, sets, criteria) -> list:
    low, high = m.z
    out = []
    nominal = criteria.cover(m.group, m.id)
    bottom = [float(b.points[:, 2].min()) - s.diameter / 2 - low
              for s in sets for b in s.bars]
    out.append(_cover(min(bottom), m, criteria,
                      name="Cover under the slab"))
    top = [high - float(b.points[:, 2].max()) - s.diameter / 2
           for s in sets for b in s.bars]
    least = nominal
    if criteria["screed"] and m.covered:
        least = max(code.UNDER_SCREED, max(s.diameter for s in sets))
    out.append(_cover(min(top), m, criteria, least,
                      "Cover on top of the slab"))
    # Of each bar, at least its diameter (7.4.7.5): the nearest of the two
    # faces.
    out += _worst([compared(
        "Cover of the main bars (their diameter)", "7.4.7.5", min(
            float(b.points[:, 2].min()) - s.diameter / 2 - low,
            high - float(b.points[:, 2].max()) - s.diameter / 2),
        s.diameter, fix="cover") for s in sets for b in s.bars])
    return out


def _in_deck(m: Slab, sets, criteria) -> list:
    """The cover of the bars of a slab on a steel deck: under the weather on
    top, and over and beside the sheet in its ribs."""
    of, low = m.deck, m.z[0]
    sheet, fill = of.get("sheet") or .0008, of["fill"]
    foot, head = of["rib"], of.get("rib_top") or of["rib"]
    ribs = np.reshape(np.array(m.ribs, float), (-1, 2, 2))
    top, under, beside = [], [], []
    for s in sets:
        for b in s.bars:
            z = b.points[:, 2] - low
            if float(z.mean()) > fill:    # the mesh over the ribs
                top.append(m.z[1] - low - float(z.max()) - s.diameter / 2)
                continue
            under.append(float(z.min()) - s.diameter / 2 - sheet)
            wide = foot + (head - foot) * float(z.min()) / fill
            p = b.points[[0, -1], :2].mean(0)
            far = [abs((q - a)[0] * (p - a)[1] - (q - a)[1] * (p - a)[0])
                   / max(float(np.hypot(*(q - a))), 1e-9) for a, q in ribs]
            if far:
                beside.append(wide / 2 - min(far) - s.diameter / 2 - sheet)
    out = []
    for some, least, name in (
            (top, None, "Cover on top of the slab"),
            (under, criteria.in_deck("low"), "Cover over the sheet"),
            (beside, criteria.in_deck("side"), "Cover beside the sheet")):
        if some:
            out.append(_cover(min(some), m, criteria, least, name))
            where = {"Cover over the sheet": "deck_low",
                     "Cover beside the sheet": "deck_side"}.get(name)
            if where and not criteria["cover"].get(where):
                # No code read here gives it: it is of the maker.
                out[-1] = replace(out[-1], result=UNVERIFIED, note=tr(
                    "say in Criteria the cover the maker of the sheet asks"))
    return out


def _slab_laps(m: Slab, meshes, concrete) -> list:
    out = []
    for s in meshes:
        cuts = _cuts(s)
        if not cuts:
            continue
        lines = {at for at, _a, _b in cuts}
        share = code.lapped_share([(a, b) for _at, a, b in cuts],
                                  len(lines))
        above = float(np.mean([b.points[0, 2] for b in s.bars])) - m.z[0]
        lb = code.basic_anchorage(concrete, s.grade, s.diameter,
                                  code.good_bond(m.thickness, above))
        out.append(compared(
            "Laps of the mesh", "9.5.2.2", min(b - a for _at, a, b in cuts),
            code.tension_lap(lb, s.diameter, share), note=tr(
                "{share} % of the bars lapped in the section",
                share=f"{share * 100:.0f}"), fix="lap"))
    return _worst(out)


# ---- other pieces ----------------------------------------------------------------

def known_steel(s: BarSet) -> bool:
    return s.grade in code.YIELD


def _other(m: Member, sets, criteria: Criteria) -> list[Check]:
    """A piece whose form has no rules here yet, or whose bars do not say of
    what steel they are: what its bars were asked to keep, and the rest told
    as not verified."""
    out = _in_deck(m, sets, criteria) if isinstance(m, Slab) and m.deck \
        else []
    covers = [s.set["cover"] for s in sets if s.set]
    if covers and not out:
        out.append(_cover(min(covers), m, criteria))
    concrete = criteria.concrete(m.group, m.id)
    laps = []
    for s in sets:
        splice = (s.set or {}).get("splice")
        longest = max((b.length for b in s.bars), default=0.0)
        if splice and longest > .6 * splice["max_length"] and known_steel(s):
            lb = code.basic_anchorage(concrete, s.grade, s.diameter, False)
            laps.append(compared(
                "Laps of the bars", "9.5.2.2", splice["lap"],
                code.tension_lap(lb, s.diameter, 1.0), fix="lap"))
    out += _worst(laps)
    strange = sorted({s.grade or "?" for s in sets if not known_steel(s)})
    if strange:
        out.append(Check("Steel of the bars", "", UNVERIFIED, unit="",
                         note=tr("“{steel}” is no CA-25, CA-50 or CA-60: tell "
                                 "it in Bars of the Piece",
                                 steel=", ".join(strange))))
    if m.why or not isinstance(m, (Column, Beam, Slab)):
        out.append(Check("Detailing of the piece", "", UNVERIFIED, unit="",
                         note=m.why))
    return out + [STRENGTH]


def _deep(m: Beam) -> bool:
    """Whether a span of the beam is that of a deep one (22.4.1)."""
    many = len(m.spans) > 1 or any(s and s.next for s in m.supports)
    ratio = code.DEEP_CONTINUOUS if many else code.DEEP_SIMPLE
    return any(m.supports) and any(
        span.clear / m.height < ratio for span in m.spans
        if None not in span.supports)


# ---- all of them ----------------------------------------------------------------

def _under(m: Column, members: Members, lines: dict) -> list[Line]:
    """The main bars of the columns below ``m`` that run up into it, in its
    own coordinates."""
    out = []
    for o in members.under(m):
        out += [b for b in _lines(m, lines.get(o.id, ()), axis=2)
                if b.end > .05]
    return out


def report(m: Member, sets, criteria: Criteria, members: Members,
           main: dict) -> Report:
    """What is verified of the piece ``m`` with the bars ``sets``; ``main``
    has the main bars of every piece."""
    checks = [_grade(m, criteria)]
    if not sets:
        checks.append(Check("Reinforcement", "", UNVERIFIED, unit="",
                            note=tr("no bars yet")))
    elif m.why or not isinstance(m, (Column, Beam, Slab)) or not all(
            map(known_steel, sets)) or all(
                layout_of(s) == "Drawn" for s in sets):
        checks += _other(m, sets, criteria)
    elif isinstance(m, Column):
        above = members.over(m)
        checks += _column(m, sets, criteria, _under(m, members, main),
                          above, [b for high in above for b in _lines(
                              m, main.get(high.id, ()), axis=2)
                              if b.start < m.height - .05],
                          bool(members.under(m)))
    elif isinstance(m, Beam):
        beyond = [_lines(m, [s for n in (support.next if support else ())
                             for s in main.get(n, ())])
                  for support in m.supports]
        if _deep(m):
            checks.append(Check(
                "Beam as high as a wall", "22.4.1", UNVERIFIED, min(
                    s.clear for s in m.spans) / m.height, unit="",
                note=tr("clear span over height: the rules of a common beam "
                        "do not serve it")))
        middles = [(s.start + s.end) / 2 for s in m.spans]
        checks += _beam(m, sets, criteria, beyond, m.id in members.carried, [
            b for b in _lines(m, [s for n in _chain(m, members)
                                  for s in main.get(n, ())])
            if any(b.start < u < b.end for u in middles)])
    else:
        checks += _slab(m, sets, criteria)
    if sets:
        checks += _stock(sets, criteria)
    return Report(m.id, m.kind, m.name, tuple(checks))


def _chain(m: Beam, members: Members) -> list[int]:
    """The other beams of the line of a beam: those that carry on from its
    ends, and from theirs."""
    seen, left = {m.id}, [m]
    while left:
        for support in left.pop().supports:
            for n in support.next if support else ():
                if n not in seen:
                    seen.add(n)
                    if isinstance(members.all.get(n), Beam):
                        left.append(members.all[n])
    return sorted(seen - {m.id})


def _told(m: Member) -> tuple:
    """The piece as values to compare: an array of many points does not say
    them all when it is written."""
    return tuple(v.tobytes() if isinstance(v, np.ndarray) else tuple(
        h.tobytes() for h in v) if k == "holes" else repr(v)
        for k, v in vars(m).items())


def _mark(s: BarSet) -> int:
    """A number that changes when the set or a bar of it does."""
    return hash((s.id, s.diameter, s.grade, repr(s.set), b"".join(
        b.points.tobytes() for b in s.bars)))


def lent(members: Members, sets: dict) -> dict:
    """The main bars of the columns that have none of their own, for those of
    the lift under them or of the foundation go on through them: ``{piece:
    sets}``, each with the bars that do."""
    out: dict = {}
    below = [(s, b, b.points[:, 2].min(), b.points[:, 2].max())
             for some in sets.values() for s in some if known_steel(s)
             and (_is_main(s) or _drawn_as(s, "starter")) for b in s.bars
             if not b.closed]
    for m in members.of("column"):
        if m.why or any(map(_is_main, sets.get(m.id, ()))):
            continue
        mine: dict = {}
        for s, b, low, high in below:
            if low > m.z[0] + .05 or high < m.z[1] - .12:
                continue
            p = m.local(b.points)
            k = int(np.abs(np.diff(p[:, 2])).argmax())
            if (np.abs(p[k, :2]) < np.array(m.size) / 2).all():
                # Without what is bent of them in the foundation.
                mine.setdefault(s.id, (s, []))[1].append(replace(
                    b, points=b.points[k:k + 2]))
        if mine:
            out[m.id] = [replace(s, host=str(m.id), bars=tuple(bars), set={
                **s.set, "layout": {"Longitudinal": {"face": "Perimeter",
                                                     "count": len(bars)}}})
                for s, bars in mine.values()]
    return out


def check(link, criteria: Criteria, kept: dict | None = None,
          forces: dict | None = None) -> list[Report]:
    """Every piece of concrete of the project against the rules, the worst
    first. What was found before is taken from ``kept``, and left there, for
    the pieces that are as they were with all that touches them. ``forces``
    are the checks of :func:`core.calc_design.verify`, by piece: with them
    what waited for the forces is answered."""
    members = bim_members.read(link)
    sets: dict = {}
    for s in bar_sets(link):
        if s.host is not None:
            sets.setdefault(int(s.host), []).append(s)
    for n, more in lent(members, sets).items():
        sets[n] = sets.get(n, []) + more
    main = {n: [s for s in found if _is_main(s) and known_steel(s)]
            for n, found in sets.items()}
    marks = {n: tuple(map(_mark, found)) for n, found in sets.items()}
    asked, before = repr(criteria.data), kept or {}
    now, out = {}, []
    for n, m in members.all.items():
        touch = []
        if isinstance(m, Column):
            touch = [o.id for o in members.under(m)] + [
                -o.id for o in members.over(m)]
        elif isinstance(m, Beam):
            touch = _chain(m, members)
        key = (asked, _told(m), marks.get(n), tuple(touch),
               n in members.carried, tuple(
            (_told(members.all[abs(i)]), marks.get(abs(i))) for i in touch))
        was = before.get(n)
        found = was[1] if was and was[0] == key else report(
            m, sets.get(n, []), criteria, members, main)
        now[n] = (key, found)
        if forces and n in forces:
            from core.calc_design import joined
            found = joined(found, forces[n])
        out.append(found)
    if kept is not None:
        kept.clear()
        kept.update(now)
    order = (FAIL, FORCE, UNVERIFIED, PASS)
    return sorted(out, key=lambda r: (order.index(r.result),
                                      -r.count(FAIL), r.kind, r.piece))
